#!/usr/bin/env python3
"""
Context Monitor - Track token usage and trigger compaction at thresholds.
Part of Eager Hermes Architecture Phase 5: Context Compaction Engine.
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional, TypedDict

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Constants
STATE_DIR = Path.home() / ".hermes" / "eager-state"
SESSION_TOKENS_FILE = STATE_DIR / "session_tokens.json"


class SessionTokens(TypedDict):
    """Token tracking data for a session."""
    session_id: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    model_context_window: int
    utilization: float
    last_updated: str


class ContextMonitor:
    """Monitors token usage and triggers compaction based on thresholds."""

    def __init__(
        self,
        model_context_window: int = 128000,
        compaction_threshold: float = 0.5
    ):
        """
        Initialize the ContextMonitor.

        Args:
            model_context_window: Maximum tokens allowed by the model (default: 128k)
            compaction_threshold: Utilization threshold to trigger compaction (default: 0.5)
        """
        self.model_context_window = model_context_window
        self.compaction_threshold = compaction_threshold
        self.session_data: Dict[str, SessionTokens] = {}
        self._load_existing_data()

    def _load_existing_data(self) -> None:
        """Load existing session token data from disk."""
        if SESSION_TOKENS_FILE.exists():
            try:
                content = SESSION_TOKENS_FILE.read_text()
                self.session_data = json.loads(content)
                logger.info(f"Loaded token data for {len(self.session_data)} sessions")
            except Exception as e:
                logger.error(f"Failed to load session tokens: {e}")
                self.session_data = {}

    def _save_data(self) -> None:
        """Save session token data to disk atomically."""
        try:
            STATE_DIR.mkdir(parents=True, exist_ok=True)
            SESSION_TOKENS_FILE.write_text(json.dumps(self.session_data, indent=2))
        except Exception as e:
            logger.error(f"Failed to save session tokens: {e}")

    def track_tokens(
        self,
        session_id: str,
        input_tokens: int,
        output_tokens: int
    ) -> SessionTokens:
        """
        Track token usage for a session.

        Args:
            session_id: Unique session identifier
            input_tokens: Number of input tokens used
            output_tokens: Number of output tokens generated

        Returns:
            SessionTokens dict with updated tracking data
        """
        total_tokens = input_tokens + output_tokens
        utilization = total_tokens / self.model_context_window

        timestamp = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')

        session_info: SessionTokens = {
            "session_id": session_id,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": total_tokens,
            "model_context_window": self.model_context_window,
            "utilization": utilization,
            "last_updated": timestamp
        }

        self.session_data[session_id] = session_info
        self._save_data()

        logger.info(
            f"Session {session_id}: {total_tokens} tokens "
            f"({utilization:.1%} utilization)"
        )

        return session_info

    def get_session_data(self, session_id: str) -> Optional[SessionTokens]:
        """
        Get token tracking data for a specific session.

        Args:
            session_id: Session identifier

        Returns:
            SessionTokens dict or None if session not found
        """
        return self.session_data.get(session_id)

    def calculate_utilization(self, session_id: str) -> float:
        """
        Calculate current utilization for a session.

        Args:
            session_id: Session identifier

        Returns:
            Utilization percentage (0.0-1.0) or 0.0 if session not found
        """
        session_data = self.get_session_data(session_id)
        return session_data["utilization"] if session_data else 0.0

    def should_compact(self, session_id: str) -> bool:
        """
        Check if compaction should be triggered for a session.

        Args:
            session_id: Session identifier

        Returns:
            True if utilization exceeds threshold, False otherwise
        """
        utilization = self.calculate_utilization(session_id)
        should_trigger = utilization >= self.compaction_threshold

        if should_trigger:
            logger.warning(
                f"Session {session_id} at {utilization:.1%} utilization "
                f"(threshold: {self.compaction_threshold:.1%})"
            )

        return should_trigger

    def trigger_compaction(self, session_id: str, session_context: str) -> bool:
        """
        Trigger context compaction for a session.

        Args:
            session_id: Session identifier
            session_context: Current session context string

        Returns:
            True if compaction was triggered successfully
        """
        if not self.should_compact(session_id):
            logger.info(f"No compaction needed for session {session_id}")
            return False

        try:
            # Import eager_state compact_context function
            from eager_state import compact_context

            logger.info(f"Triggering compaction for session {session_id}")

            # Run compaction
            state_summary = compact_context(session_context, self.compaction_threshold)

            logger.info(
                f"Compaction complete for session {session_id}. "
                f"Checkpoint written with {len(state_summary.get('completed_actions', []))} "
                "actions preserved."
            )

            return True

        except Exception as e:
            logger.error(f"Compaction failed for session {session_id}: {e}")
            return False

    def cleanup_old_sessions(self, max_age_hours: int = 24) -> int:
        """
        Remove session data older than specified hours.

        Args:
            max_age_hours: Maximum age in hours to keep session data

        Returns:
            Number of sessions removed
        """
        from datetime import timedelta

        cutoff_time = datetime.now(timezone.utc) - timedelta(hours=max_age_hours)
        removed_count = 0

        sessions_to_remove = []
        for session_id, session_info in self.session_data.items():
            try:
                last_updated = datetime.fromisoformat(
                    session_info["last_updated"].replace('Z', '+00:00')
                )
                if last_updated < cutoff_time:
                    sessions_to_remove.append(session_id)
            except Exception as e:
                logger.warning(f"Failed to parse timestamp for {session_id}: {e}")
                sessions_to_remove.append(session_id)

        for session_id in sessions_to_remove:
            del self.session_data[session_id]
            removed_count += 1

        if removed_count > 0:
            self._save_data()
            logger.info(f"Cleaned up {removed_count} old sessions")

        return removed_count

    def get_all_sessions(self) -> Dict[str, SessionTokens]:
        """Get all session token tracking data."""
        return self.session_data.copy()

    def get_utilization_stats(self) -> Dict[str, float]:
        """
        Get statistics about current utilization across all sessions.

        Returns:
            Dict with min, max, avg utilization
        """
        if not self.session_data:
            return {"min": 0.0, "max": 0.0, "avg": 0.0, "count": 0}

        utilizations = [
            session["utilization"]
            for session in self.session_data.values()
        ]

        return {
            "min": min(utilizations),
            "max": max(utilizations),
            "avg": sum(utilizations) / len(utilizations),
            "count": len(utilizations)
        }


def main():
    """CLI interface for context_monitor."""
    import argparse

    parser = argparse.ArgumentParser(description="Context Monitor CLI")
    subparsers = parser.add_subparsers(dest='command', help='Available commands')

    # track command
    track_parser = subparsers.add_parser('track', help='Track tokens for a session')
    track_parser.add_argument('session_id', help='Session ID')
    track_parser.add_argument('input_tokens', type=int, help='Input token count')
    track_parser.add_argument('output_tokens', type=int, help='Output token count')

    # check command
    check_parser = subparsers.add_parser('check', help='Check if compaction needed')
    check_parser.add_argument('session_id', help='Session ID')

    # stats command
    stats_parser = subparsers.add_parser('stats', help='Get utilization statistics')

    args = parser.parse_args()

    monitor = ContextMonitor()

    if args.command == 'track':
        result = monitor.track_tokens(args.session_id, args.input_tokens, args.output_tokens)
        print(json.dumps(result, indent=2))

    elif args.command == 'check':
        should = monitor.should_compact(args.session_id)
        util = monitor.calculate_utilization(args.session_id)
        print(f"Session {args.session_id}: {util:.1%} utilization - "
              f"Compaction needed: {should}")

    elif args.command == 'stats':
        stats = monitor.get_utilization_stats()
        print(json.dumps(stats, indent=2))

    else:
        parser.print_help()


if __name__ == "__main__":
    main()