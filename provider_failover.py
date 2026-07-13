#!/usr/bin/env python3
"""
Provider Failover - Automatic failover and health checking for model providers.
Part of Eager Hermes Architecture Phase 6: Model-Agnostic MCP Integration.
"""

import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, TypedDict

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Constants
STATE_DIR = Path.home() / ".hermes" / "eager-state"
FAILOVER_CONFIG_FILE = STATE_DIR / "failover_config.json"
FAILOVER_LOG = STATE_DIR / "failover.log"
HEALTH_CHECK_INTERVAL = 60  # seconds
MAX_RETRY_ATTEMPTS = 3
RETRY_DELAY = 2  # seconds


class ProviderConfig(TypedDict):
    """Configuration for a provider."""
    name: str
    priority: int
    models: List[str]
    enabled: bool
    health_check_url: Optional[str]
    timeout: int


class FailoverEvent(TypedDict):
    """Record of a failover event."""
    timestamp: str
    from_provider: str
    to_provider: str
    reason: str
    attempt_number: int
    success: bool


class ProviderFailover:
    """Manages provider failover and health checking."""

    def __init__(self, config_path: Optional[Path] = None):
        """
        Initialize the ProviderFailover system.

        Args:
            config_path: Optional path to failover configuration file
        """
        self.config_path = config_path or FAILOVER_CONFIG_FILE
        self.config = self._load_config()
        self.providers = self.config.get("providers", [])
        self.failover_history: List[FailoverEvent] = []
        self._load_history()

    def _load_config(self) -> Dict[str, Any]:
        """Load failover configuration from file."""
        default_config = {
            "providers": [
                {
                    "name": "ollama",
                    "priority": 1,
                    "models": ["qwen2.5-coder:14b", "qwen3.5-tools"],
                    "enabled": True,
                    "health_check_url": None,
                    "timeout": 60
                },
                {
                    "name": "zhipu",
                    "priority": 2,
                    "models": ["glm-4.7"],
                    "enabled": True,
                    "health_check_url": "https://open.bigmodel.cn/api/paas/v4/models",
                    "timeout": 30
                },
                {
                    "name": "openai",
                    "priority": 3,
                    "models": ["gpt-4o-mini", "gpt-4o"],
                    "enabled": True,
                    "health_check_url": "https://api.openai.com/v1/models",
                    "timeout": 30
                },
                {
                    "name": "anthropic",
                    "priority": 4,
                    "models": ["claude-3.5-sonnet"],
                    "enabled": True,
                    "health_check_url": "https://api.anthropic.com/v1/models",
                    "timeout": 30
                }
            ],
            "max_retry_attempts": MAX_RETRY_ATTEMPTS,
            "retry_delay": RETRY_DELAY,
            "health_check_interval": HEALTH_CHECK_INTERVAL
        }

        if not self.config_path.exists():
            self._save_config(default_config)
            return default_config

        try:
            content = self.config_path.read_text()
            return json.loads(content)
        except Exception as e:
            logger.error(f"Failed to load failover config: {e}")
            return default_config

    def _save_config(self, config: Dict[str, Any]) -> None:
        """Save failover configuration to file."""
        try:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            self.config_path.write_text(json.dumps(config, indent=2))
        except Exception as e:
            logger.error(f"Failed to save failover config: {e}")

    def _load_history(self) -> None:
        """Load failover history from log file."""
        if not FAILOVER_LOG.exists():
            return

        try:
            content = FAILOVER_LOG.read_text()
            lines = content.strip().split('\n')

            for line in lines:
                try:
                    event = json.loads(line)
                    self.failover_history.append(event)
                except json.JSONDecodeError:
                    continue

        except Exception as e:
            logger.error(f"Failed to load failover history: {e}")

    def _log_event(self, event: FailoverEvent) -> None:
        """Log a failover event."""
        self.failover_history.append(event)

        try:
            with open(FAILOVER_LOG, 'a') as f:
                f.write(json.dumps(event) + '\n')
        except Exception as e:
            logger.error(f"Failed to log failover event: {e}")

    def get_enabled_providers(self) -> List[ProviderConfig]:
        """
        Get list of enabled providers sorted by priority.

        Returns:
            List of enabled provider configs
        """
        enabled = [p for p in self.providers if p.get("enabled", True)]
        return sorted(enabled, key=lambda x: x.get("priority", 999))

    def get_provider_config(self, provider_name: str) -> Optional[ProviderConfig]:
        """
        Get configuration for a specific provider.

        Args:
            provider_name: Name of the provider

        Returns:
            ProviderConfig or None if not found
        """
        for provider in self.providers:
            if provider["name"] == provider_name:
                return provider
        return None

    def health_check(self, provider_name: str) -> bool:
        """
        Perform health check on a provider.

        Args:
            provider_name: Name of the provider to check

        Returns:
            True if provider is healthy, False otherwise
        """
        provider = self.get_provider_config(provider_name)
        if not provider:
            logger.warning(f"Provider {provider_name} not found")
            return False

        if not provider.get("enabled", True):
            logger.info(f"Provider {provider_name} is disabled")
            return False

        try:
            # Ollama: check via CLI
            if provider_name == "ollama":
                import subprocess
                result = subprocess.run(
                    ["ollama", "list"],
                    capture_output=True,
                    timeout=provider.get("timeout", 30)
                )
                return result.returncode == 0

            # Other providers: check via HTTP (simplified)
            # In production, this would use actual HTTP requests
            logger.info(f"Health check for {provider_name}: assuming healthy")
            return True

        except Exception as e:
            logger.error(f"Health check failed for {provider_name}: {e}")
            return False

    def get_primary_provider(self, model: Optional[str] = None) -> Optional[str]:
        """
        Get the primary (highest priority) provider for a model.

        Args:
            model: Optional model name to find provider for

        Returns:
            Provider name or None
        """
        enabled_providers = self.get_enabled_providers()

        if model:
            # Find provider that supports this model
            for provider in enabled_providers:
                if model in provider.get("models", []):
                    return provider["name"]

        # Return highest priority provider
        return enabled_providers[0]["name"] if enabled_providers else None

    def get_backup_providers(
        self,
        exclude_provider: Optional[str] = None,
        model: Optional[str] = None
    ) -> List[str]:
        """
        Get list of backup providers (excluding specified provider).

        Args:
            exclude_provider: Provider to exclude from list
            model: Optional model name to filter by

        Returns:
            List of backup provider names
        """
        enabled = self.get_enabled_providers()
        backups = []

        for provider in enabled:
            if provider["name"] == exclude_provider:
                continue

            if model and model not in provider.get("models", []):
                continue

            backups.append(provider["name"])

        return backups

    def failover(
        self,
        failed_provider: str,
        model: Optional[str] = None,
        reason: str = "Provider failure"
    ) -> Optional[str]:
        """
        Execute failover to next available provider.

        Args:
            failed_provider: Name of provider that failed
            model: Optional model name to preserve
            reason: Reason for failover

        Returns:
            New provider name or None if no backups available
        """
        timestamp = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')

        logger.warning(f"Failover initiated from {failed_provider}: {reason}")

        # Get backup providers
        backups = self.get_backup_providers(failed_provider, model)

        if not backups:
            logger.error("No backup providers available")
            event: FailoverEvent = {
                "timestamp": timestamp,
                "from_provider": failed_provider,
                "to_provider": "",
                "reason": reason,
                "attempt_number": 1,
                "success": False
            }
            self._log_event(event)
            return None

        # Try each backup in priority order
        for attempt, backup_provider in enumerate(backups, start=1):
            logger.info(f"Attempting failover to {backup_provider} (attempt {attempt})")

            # Check health of backup
            if not self.health_check(backup_provider):
                logger.warning(f"Backup provider {backup_provider} unhealthy, skipping")
                continue

            # Successful failover
            logger.info(f"Failover successful: {failed_provider} -> {backup_provider}")

            event: FailoverEvent = {
                "timestamp": timestamp,
                "from_provider": failed_provider,
                "to_provider": backup_provider,
                "reason": reason,
                "attempt_number": attempt,
                "success": True
            }
            self._log_event(event)

            return backup_provider

        # All backups failed
        logger.error("All backup providers failed or unhealthy")
        event: FailoverEvent = {
            "timestamp": timestamp,
            "from_provider": failed_provider,
            "to_provider": "",
            "reason": reason,
            "attempt_number": len(backups),
            "success": False
        }
        self._log_event(event)

        return None

    def invoke_with_failover(
        self,
        provider: str,
        model: str,
        invoke_func: Any,
        *args,
        **kwargs
    ) -> Any:
        """
        Invoke a function with automatic failover on failure.

        Args:
            provider: Initial provider to use
            model: Model name
            invoke_func: Function to call (should accept provider and model)
            *args: Additional arguments for invoke_func
            **kwargs: Additional keyword arguments for invoke_func

        Returns:
            Result from invoke_func or raises exception if all providers fail

        Raises:
            RuntimeError: If all providers fail
        """
        current_provider = provider
        attempt = 0
        max_attempts = self.config.get("max_retry_attempts", MAX_RETRY_ATTEMPTS)

        while attempt < max_attempts:
            try:
                logger.info(f"Invoking with {current_provider} (attempt {attempt + 1})")

                # Call the invoke function
                result = invoke_func(current_provider, model, *args, **kwargs)
                return result

            except Exception as e:
                attempt += 1
                logger.error(f"Invocation failed on {current_provider}: {e}")

                # Check if we should retry or failover
                if attempt < max_attempts:
                    retry_delay = self.config.get("retry_delay", RETRY_DELAY)
                    logger.info(f"Retrying in {retry_delay} seconds...")
                    time.sleep(retry_delay)
                    continue

                # Max retries reached, trigger failover
                backup = self.failover(
                    current_provider,
                    model,
                    f"Invocation failed after {attempt} attempts: {str(e)}"
                )

                if backup:
                    current_provider = backup
                    attempt = 0  # Reset attempt counter for new provider
                    logger.info(f"Continuing with backup provider: {backup}")
                else:
                    raise RuntimeError(f"All providers failed for model {model}")

        raise RuntimeError(f"Failed after {max_attempts} attempts across all providers")

    def get_failover_stats(self) -> Dict[str, Any]:
        """
        Get statistics about failover events.

        Returns:
            Dict with failover statistics
        """
        if not self.failover_history:
            return {
                "total_events": 0,
                "successful_failovers": 0,
                "failed_failovers": 0,
                "most_common_source": None,
                "most_common_target": None
            }

        successful = [e for e in self.failover_history if e["success"]]
        failed = [e for e in self.failover_history if not e["success"]]

        # Count most common providers
        source_counts = {}
        target_counts = {}

        for event in successful:
            source = event["from_provider"]
            target = event["to_provider"]
            source_counts[source] = source_counts.get(source, 0) + 1
            target_counts[target] = target_counts.get(target, 0) + 1

        most_common_source = max(source_counts.keys(), key=lambda k: source_counts[k]) if source_counts else None
        most_common_target = max(target_counts.keys(), key=lambda k: target_counts[k]) if target_counts else None

        return {
            "total_events": len(self.failover_history),
            "successful_failovers": len(successful),
            "failed_failovers": len(failed),
            "most_common_source": most_common_source,
            "most_common_target": most_common_target,
            "recent_events": self.failover_history[-10:]
        }


def main():
    """CLI interface for Provider Failover."""
    import argparse

    parser = argparse.ArgumentParser(description="Provider Failover CLI")
    subparsers = parser.add_subparsers(dest='command', help='Available commands')

    # health-check command
    health_parser = subparsers.add_parser('health-check', help='Check provider health')
    health_parser.add_argument('provider', help='Provider name')

    # get-primary command
    primary_parser = subparsers.add_parser('get-primary', help='Get primary provider')
    primary_parser.add_argument('--model', help='Optional model name')

    # get-backups command
    backup_parser = subparsers.add_parser('get-backups', help='Get backup providers')
    backup_parser.add_argument('--exclude', help='Provider to exclude')
    backup_parser.add_argument('--model', help='Optional model name')

    # failover command
    failover_parser = subparsers.add_parser('failover', help='Execute failover')
    failover_parser.add_argument('from_provider', help='Failed provider name')
    failover_parser.add_argument('--model', help='Model name')
    failover_parser.add_argument('--reason', default='Manual failover', help='Reason for failover')

    # stats command
    stats_parser = subparsers.add_parser('stats', help='Get failover statistics')

    args = parser.parse_args()

    failover = ProviderFailover()

    if args.command == 'health-check':
        healthy = failover.health_check(args.provider)
        print(f"{args.provider}: {'HEALTHY' if healthy else 'UNHEALTHY'}")

    elif args.command == 'get-primary':
        primary = failover.get_primary_provider(args.model)
        print(f"Primary provider: {primary or 'None'}")

    elif args.command == 'get-backups':
        backups = failover.get_backup_providers(args.exclude, args.model)
        print(f"Backup providers: {', '.join(backups) if backups else 'None'}")

    elif args.command == 'failover':
        backup = failover.failover(args.from_provider, args.model, args.reason)
        if backup:
            print(f"Failover successful: {args.from_provider} -> {backup}")
        else:
            print(f"Failover failed: No backup providers available")

    elif args.command == 'stats':
        stats = failover.get_failover_stats()
        print(json.dumps(stats, indent=2))

    else:
        parser.print_help()


if __name__ == "__main__":
    main()