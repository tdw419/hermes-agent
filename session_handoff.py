#!/usr/bin/env python3
"""
Session Handoff - Implement seamless context handoff with checkpoint loading.
Part of Eager Hermes Architecture Phase 5: Context Compaction Engine.
"""

import logging
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional, TypedDict

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Constants
STATE_DIR = Path.home() / ".hermes" / "eager-state"
CHECKPOINT_FILE = STATE_DIR / "checkpoint.md"
HANDOFF_LOG = STATE_DIR / "handoff.log"


class HandoffResult(TypedDict):
    """Result of a session handoff operation."""
    success: bool
    old_session_id: Optional[str]
    new_session_id: Optional[str]
    checkpoint_path: str
    timestamp: str
    error: Optional[str]


def load_checkpoint() -> str:
    """
    Load the most recent checkpoint.md file.

    Returns:
        Checkpoint content as string, or empty string if not found
    """
    if not CHECKPOINT_FILE.exists():
        logger.warning(f"No checkpoint file found at {CHECKPOINT_FILE}")
        return ""

    try:
        content = CHECKPOINT_FILE.read_text()
        logger.info(f"Loaded checkpoint from {CHECKPOINT_FILE}")
        return content
    except Exception as e:
        logger.error(f"Failed to load checkpoint: {e}")
        return ""


def parse_checkpoint(checkpoint_content: str) -> Dict[str, str]:
    """
    Parse checkpoint content into structured data.

    Args:
        checkpoint_content: Raw checkpoint markdown content

    Returns:
        Dict with extracted fields (current_task, completed_actions, etc.)
    """
    result = {
        "current_task": "",
        "completed_actions": "",
        "pending_decisions": "",
        "timestamp": ""
    }

    if not checkpoint_content:
        return result

    lines = checkpoint_content.split('\n')
    current_section = None
    section_content = []

    for line in lines:
        line = line.rstrip()

        # Detect section headers
        if line.startswith('## '):
            # Save previous section
            if current_section:
                result[current_section] = '\n'.join(section_content).strip()

            # Start new section
            section_name = line[3:].lower().replace(' ', '_')
            current_section = section_name
            section_content = []

        elif current_section:
            section_content.append(line)

        # Extract timestamp from header
        if line.startswith('**Timestamp**:'):
            result["timestamp"] = line.split(':', 1)[1].strip()

    # Save last section
    if current_section:
        result[current_section] = '\n'.join(section_content).strip()

    return result


def generate_handoff_prompt(checkpoint_data: Dict[str, str]) -> str:
    """
    Generate a prompt for the new session based on checkpoint data.

    Args:
        checkpoint_data: Parsed checkpoint data

    Returns:
        Formatted prompt string for session continuation
    """
    prompt_parts = [
        "# Session Handoff Context",
        "",
        f"**Handoff Time**: {datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')}",
        "",
    ]

    if checkpoint_data.get("timestamp"):
        prompt_parts.append(f"**Original Checkpoint**: {checkpoint_data['timestamp']}")
        prompt_parts.append("")

    if checkpoint_data.get("current_task"):
        prompt_parts.append("## Current Task")
        prompt_parts.append(checkpoint_data["current_task"])
        prompt_parts.append("")

    if checkpoint_data.get("completed_actions"):
        prompt_parts.append("## Completed Actions")
        prompt_parts.append(checkpoint_data["completed_actions"])
        prompt_parts.append("")

    if checkpoint_data.get("pending_decisions"):
        prompt_parts.append("## Pending Decisions")
        prompt_parts.append(checkpoint_data["pending_decisions"])
        prompt_parts.append("")

    prompt_parts.extend([
        "## Next Steps",
        "Continue from this checkpoint with preserved state.",
        "Use the context above to resume the task without losing progress."
    ])

    return '\n'.join(prompt_parts)


def handoff_session(
    session_id: Optional[str] = None,
    checkpoint_data: Optional[Dict[str, str]] = None,
    dry_run: bool = False
) -> HandoffResult:
    """
    Execute a session handoff with context preservation.

    Args:
        session_id: Current session ID (for logging)
        checkpoint_data: Optional pre-parsed checkpoint data
        dry_run: If True, don't actually spawn new session

    Returns:
        HandoffResult dict with operation status
    """
    timestamp = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
    old_session = session_id or "unknown"
    new_session = None
    error = None

    logger.info(f"Starting session handoff from {old_session}")

    try:
        # Load checkpoint if not provided
        if checkpoint_data is None:
            checkpoint_content = load_checkpoint()
            if not checkpoint_content:
                error = "No checkpoint available for handoff"
                logger.error(error)
                return {
                    "success": False,
                    "old_session_id": old_session,
                    "new_session_id": None,
                    "checkpoint_path": str(CHECKPOINT_FILE),
                    "timestamp": timestamp,
                    "error": error
                }
            checkpoint_data = parse_checkpoint(checkpoint_content)

        # Generate handoff prompt
        handoff_prompt = generate_handoff_prompt(checkpoint_data)

        logger.info("Handoff prompt generated:")
        logger.info(handoff_prompt)

        if dry_run:
            logger.info("DRY RUN: Not spawning new session")
            new_session = "dry_run_session"
        else:
            # In a real Hermes integration, this would spawn a new session
            # For now, we simulate by writing to a handoff prompt file
            handoff_prompt_file = STATE_DIR / "handoff_prompt.md"
            handoff_prompt_file.write_text(handoff_prompt)

            logger.info(f"Handoff prompt written to {handoff_prompt_file}")

            # In production, this would call Hermes API to spawn new session
            # new_session = hermes.spawn_session(prompt=handoff_prompt, ...)
            new_session = f"handoff_{int(datetime.now().timestamp())}"

        # Log the handoff
        log_entry = (
            f"{timestamp} | {old_session} -> {new_session} | "
            f"SUCCESS | Checkpoint: {CHECKPOINT_FILE}\n"
        )
        with open(HANDOFF_LOG, 'a') as f:
            f.write(log_entry)

        logger.info(f"Session handoff complete: {old_session} -> {new_session}")

        return {
            "success": True,
            "old_session_id": old_session,
            "new_session_id": new_session,
            "checkpoint_path": str(CHECKPOINT_FILE),
            "timestamp": timestamp,
            "error": None
        }

    except Exception as e:
        error = str(e)
        logger.error(f"Session handoff failed: {error}")

        # Log the failure
        log_entry = (
            f"{timestamp} | {old_session} -> None | "
            f"FAILED | Error: {error}\n"
        )
        with open(HANDOFF_LOG, 'a') as f:
            f.write(log_entry)

        return {
            "success": False,
            "old_session_id": old_session,
            "new_session_id": None,
            "checkpoint_path": str(CHECKPOINT_FILE),
            "timestamp": timestamp,
            "error": error
        }


def verify_handoff_integrity(checkpoint_path: Path) -> bool:
    """
    Verify that checkpoint file is valid and can be parsed.

    Args:
        checkpoint_path: Path to checkpoint file

    Returns:
        True if checkpoint is valid, False otherwise
    """
    if not checkpoint_path.exists():
        logger.error(f"Checkpoint file not found: {checkpoint_path}")
        return False

    try:
        content = checkpoint_path.read_text()

        # Basic validation
        if not content.strip():
            logger.error("Checkpoint file is empty")
            return False

        if "Context Compaction Checkpoint" not in content:
            logger.warning("Checkpoint missing expected header")

        # Parse to verify structure
        parsed = parse_checkpoint(content)

        # Check for required fields
        if not any(parsed.values()):
            logger.error("Checkpoint contains no parsable data")
            return False

        logger.info("Checkpoint integrity verified")
        return True

    except Exception as e:
        logger.error(f"Checkpoint verification failed: {e}")
        return False


def get_handoff_history(limit: int = 10) -> list:
    """
    Get recent handoff history from log.

    Args:
        limit: Maximum number of entries to return

    Returns:
        List of handoff log entries
    """
    if not HANDOFF_LOG.exists():
        return []

    try:
        content = HANDOFF_LOG.read_text()
        lines = content.strip().split('\n')

        # Return last N lines
        return lines[-limit:] if lines else []

    except Exception as e:
        logger.error(f"Failed to read handoff history: {e}")
        return []


def main():
    """CLI interface for session_handoff."""
    import argparse

    parser = argparse.ArgumentParser(description="Session Handoff CLI")
    subparsers = parser.add_subparsers(dest='command', help='Available commands')

    # handoff command
    handoff_parser = subparsers.add_parser('handoff', help='Execute session handoff')
    handoff_parser.add_argument('--session-id', help='Current session ID')
    handoff_parser.add_argument('--dry-run', action='store_true',
                                help='Simulate handoff without spawning session')

    # verify command
    verify_parser = subparsers.add_parser('verify', help='Verify checkpoint integrity')

    # history command
    history_parser = subparsers.add_parser('history', help='Get handoff history')
    history_parser.add_argument('--limit', type=int, default=10,
                                help='Max entries to return')

    args = parser.parse_args()

    if args.command == 'handoff':
        result = handoff_session(
            session_id=args.session_id,
            dry_run=args.dry_run
        )
        print(f"Handoff {'SUCCESS' if result['success'] else 'FAILED'}")
        if result['error']:
            print(f"Error: {result['error']}")
        print(f"New session: {result.get('new_session_id', 'N/A')}")

    elif args.command == 'verify':
        valid = verify_handoff_integrity(CHECKPOINT_FILE)
        print(f"Checkpoint valid: {valid}")

    elif args.command == 'history':
        history = get_handoff_history(args.limit)
        if history:
            print("Recent handoffs:")
            for entry in history:
                print(f"  {entry}")
        else:
            print("No handoff history found")

    else:
        parser.print_help()


if __name__ == "__main__":
    main()