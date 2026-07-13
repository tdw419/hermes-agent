#!/usr/bin/env python3
"""
Provider Observability - Track latency, success rate, error types per provider with metrics export.
Part of Eager Hermes Architecture Phase 6: Model-Agnostic MCP Integration.
"""

import json
import logging
import time
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, TypedDict
from dataclasses import dataclass, asdict

# Import observability infrastructure
try:
    from mcp_observability import MetricsManager
    OBSERVABILITY_AVAILABLE = True
except ImportError:
    MetricsManager = None
    OBSERVABILITY_AVAILABLE = False
    logging.warning("mcp_observability not available - running in standalone mode")

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Constants
STATE_DIR = Path.home() / ".hermes" / "eager-state"
PROVIDER_METRICS_FILE = STATE_DIR / "provider_metrics.json"
HEALTH_STATUS_FILE = STATE_DIR / "provider_health.json"
ALERT_LOG = STATE_DIR / "provider_alerts.log"


@dataclass
class ProviderHealthStatus:
    """Health status for a provider."""
    provider: str
    healthy: bool
    success_rate: float
    avg_latency_ms: float
    error_rate: float
    rate_limited: bool
    last_check: str
    uptime_percent: float


@dataclass
class ProviderMetrics:
    """Metrics for a specific provider."""
    provider: str
    total_requests: int
    successful_requests: int
    failed_requests: int
    total_cost_usd: float
    avg_latency_ms: float
    p50_latency_ms: float
    p95_latency_ms: float
    p99_latency_ms: float
    error_types: Dict[str, int]
    success_rate: float
    error_rate: float
    rate_limited: bool


class ProviderObservability:
    """
    Track provider-level metrics including latency, success rate, error types,
    cost tracking, and health monitoring.
    """

    def __init__(self, config_path: Optional[Path] = None):
        """
        Initialize Provider Observability.

        Args:
            config_path: Optional path to configuration file
        """
        self.config_path = config_path or STATE_DIR / "provider_observability_config.json"
        self.config = self._load_config()

        # Initialize metrics storage
        self.provider_data = defaultdict(lambda: {
            "latencies": [],
            "errors": defaultdict(int),
            "costs": [],
            "timestamps": [],
            "success_count": 0,
            "failure_count": 0
        })

        # Initialize observability integration
        self.metrics_manager = MetricsManager() if OBSERVABILITY_AVAILABLE and MetricsManager else None

        # Health thresholds
        self.health_thresholds = self.config.get("health_thresholds", {
            "min_success_rate": 0.90,
            "max_error_rate": 0.10,
            "max_latency_ms": 5000.0,
            "rate_limit_latency_ms": 2000.0
        })

        # Load existing metrics
        self._load_metrics()

        logger.info("Provider Observability initialized")

    def _load_config(self) -> Dict[str, Any]:
        """Load provider observability configuration."""
        default_config = {
            "health_thresholds": {
                "min_success_rate": 0.90,
                "max_error_rate": 0.10,
                "max_latency_ms": 5000.0,
                "rate_limit_latency_ms": 2000.0
            },
            "retention_hours": 24,
            "export_formats": ["json", "prometheus"],
            "alert_cooldown_seconds": 300
        }

        if not self.config_path.exists():
            self._save_config(default_config)
            return default_config

        try:
            content = self.config_path.read_text()
            return json.loads(content)
        except Exception as e:
            logger.error(f"Failed to load config: {e}")
            return default_config

    def _save_config(self, config: Dict[str, Any]) -> None:
        """Save provider observability configuration."""
        try:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            self.config_path.write_text(json.dumps(config, indent=2))
        except Exception as e:
            logger.error(f"Failed to save config: {e}")

    def _load_metrics(self) -> None:
        """Load existing metrics from disk."""
        if not PROVIDER_METRICS_FILE.exists():
            return

        try:
            content = PROVIDER_METRICS_FILE.read_text()
            data = json.loads(content)

            for provider, metrics in data.get("providers", {}).items():
                self.provider_data[provider] = {
                    "latencies": metrics.get("latencies", []),
                    "errors": defaultdict(int, metrics.get("error_types", {})),
                    "costs": metrics.get("costs", []),
                    "timestamps": metrics.get("timestamps", []),
                    "success_count": metrics.get("success_count", 0),
                    "failure_count": metrics.get("failure_count", 0)
                }

            logger.info(f"Loaded metrics for {len(self.provider_data)} providers")

        except Exception as e:
            logger.error(f"Failed to load metrics: {e}")

    def _save_metrics(self) -> None:
        """Save metrics to disk."""
        try:
            data = {
                "last_updated": datetime.now(timezone.utc).isoformat(),
                "providers": {}
            }

            for provider, metrics in self.provider_data.items():
                data["providers"][provider] = {
                    "latencies": metrics["latencies"][-1000:],  # Keep last 1000
                    "error_types": dict(metrics["errors"]),
                    "costs": metrics["costs"][-1000:],
                    "timestamps": metrics["timestamps"][-1000:],
                    "success_count": metrics["success_count"],
                    "failure_count": metrics["failure_count"]
                }

            PROVIDER_METRICS_FILE.write_text(json.dumps(data, indent=2))

        except Exception as e:
            logger.error(f"Failed to save metrics: {e}")

    def record_invocation(
        self,
        provider: str,
        model: str,
        success: bool,
        latency_ms: float,
        cost_usd: float = 0.0,
        error_type: Optional[str] = None
    ) -> None:
        """
        Record a provider invocation with metrics.

        Args:
            provider: Provider name (ollama, openai, anthropic, zhipu)
            model: Model name used
            success: Whether invocation succeeded
            latency_ms: Request latency in milliseconds
            cost_usd: Cost in USD
            error_type: Type of error (if failed)
        """
        timestamp = datetime.now(timezone.utc).isoformat()

        # Update provider-specific metrics
        self.provider_data[provider]["latencies"].append(latency_ms)
        self.provider_data[provider]["costs"].append(cost_usd)
        self.provider_data[provider]["timestamps"].append(timestamp)

        if success:
            self.provider_data[provider]["success_count"] += 1
        else:
            self.provider_data[provider]["failure_count"] += 1
            if error_type:
                self.provider_data[provider]["errors"][error_type] += 1

        # Forward to metrics manager if available
        if self.metrics_manager:
            self.metrics_manager.record_invocation(
                provider=provider,
                model=model,
                success=success,
                latency_ms=latency_ms,
                error_type=error_type
            )

        # Save metrics
        self._save_metrics()

        # Check health and alerts
        self._check_provider_health(provider)

    def get_provider_metrics(self, provider: str) -> Optional[ProviderMetrics]:
        """
        Get aggregated metrics for a specific provider.

        Args:
            provider: Provider name

        Returns:
            ProviderMetrics dict or None if not found
        """
        if provider not in self.provider_data:
            return None

        data = self.provider_data[provider]
        latencies = data["latencies"]

        if not latencies:
            return None

        total_requests = data["success_count"] + data["failure_count"]
        success_rate = data["success_count"] / total_requests if total_requests > 0 else 0.0
        error_rate = data["failure_count"] / total_requests if total_requests > 0 else 0.0

        # Calculate latency percentiles
        sorted_latencies = sorted(latencies)
        avg_latency = sum(latencies) / len(latencies)
        p50 = self._percentile(sorted_latencies, 50)
        p95 = self._percentile(sorted_latencies, 95)
        p99 = self._percentile(sorted_latencies, 99)

        return ProviderMetrics(
            provider=provider,
            total_requests=total_requests,
            successful_requests=data["success_count"],
            failed_requests=data["failure_count"],
            total_cost_usd=sum(data["costs"]),
            avg_latency_ms=round(avg_latency, 2),
            p50_latency_ms=round(p50, 2),
            p95_latency_ms=round(p95, 2),
            p99_latency_ms=round(p99, 2),
            error_types=dict(data["errors"]),
            success_rate=round(success_rate, 4),
            error_rate=round(error_rate, 4),
            rate_limited=self._detect_rate_limiting(provider)
        )

    def get_all_provider_metrics(self) -> Dict[str, ProviderMetrics]:
        """
        Get metrics for all providers.

        Returns:
            Dict mapping provider names to ProviderMetrics
        """
        metrics = {}
        for provider in self.provider_data.keys():
            provider_metrics = self.get_provider_metrics(provider)
            if provider_metrics:
                metrics[provider] = provider_metrics

        return metrics

    def check_provider_health(self, provider: str) -> ProviderHealthStatus:
        """
        Check health status for a provider.

        Args:
            provider: Provider name

        Returns:
            ProviderHealthStatus dict
        """
        metrics = self.get_provider_metrics(provider)

        if not metrics:
            return ProviderHealthStatus(
                provider=provider,
                healthy=False,
                success_rate=0.0,
                avg_latency_ms=0.0,
                error_rate=1.0,
                rate_limited=False,
                last_check=datetime.now(timezone.utc).isoformat(),
                uptime_percent=0.0
            )

        # Check health thresholds
        healthy = (
            metrics.success_rate >= self.health_thresholds["min_success_rate"] and
            metrics.error_rate <= self.health_thresholds["max_error_rate"] and
            metrics.avg_latency_ms <= self.health_thresholds["max_latency_ms"]
        )

        return ProviderHealthStatus(
            provider=provider,
            healthy=healthy,
            success_rate=metrics.success_rate,
            avg_latency_ms=metrics.avg_latency_ms,
            error_rate=metrics.error_rate,
            rate_limited=metrics.rate_limited,
            last_check=datetime.now(timezone.utc).isoformat(),
            uptime_percent=metrics.success_rate * 100
        )

    def get_all_health_status(self) -> Dict[str, ProviderHealthStatus]:
        """
        Get health status for all providers.

        Returns:
            Dict mapping provider names to ProviderHealthStatus
        """
        status = {}
        for provider in self.provider_data.keys():
            status[provider] = self.check_provider_health(provider)

        # Save health status to file
        try:
            HEALTH_STATUS_FILE.write_text(json.dumps(
                {k: asdict(v) for k, v in status.items()},
                indent=2
            ))
        except Exception as e:
            logger.error(f"Failed to save health status: {e}")

        return status

    def _detect_rate_limiting(self, provider: str) -> bool:
        """
        Detect if provider is rate limiting based on latency patterns.

        Args:
            provider: Provider name

        Returns:
            True if rate limiting detected
        """
        if provider not in self.provider_data:
            return False

        latencies = self.provider_data[provider]["latencies"]
        if len(latencies) < 10:
            return False

        # Check if recent latencies are significantly higher
        recent_latencies = latencies[-10:]
        avg_recent = sum(recent_latencies) / len(recent_latencies)

        return avg_recent > self.health_thresholds["rate_limit_latency_ms"]

    @staticmethod
    def _percentile(sorted_list: List[float], percentile: int) -> float:
        """Calculate percentile value."""
        if not sorted_list:
            return 0.0

        index = int((percentile / 100) * len(sorted_list))
        return sorted_list[min(index, len(sorted_list) - 1)]

    def _check_provider_health(self, provider: str) -> None:
        """
        Check provider health and log alerts if needed.

        Args:
            provider: Provider name
        """
        health = self.check_provider_health(provider)

        if not health.healthy:
            alert_message = (
                f"UNHEALTHY PROVIDER: {provider} "
                f"(success_rate: {health.success_rate:.2%}, "
                f"avg_latency: {health.avg_latency_ms:.2f}ms, "
                f"error_rate: {health.error_rate:.2%})"
            )
            self._log_alert(alert_message)

        if health.rate_limited:
            alert_message = f"RATE LIMITING DETECTED: {provider}"
            self._log_alert(alert_message)

    def _log_alert(self, message: str) -> None:
        """
        Log an alert to the alert log file.

        Args:
            message: Alert message
        """
        timestamp = datetime.now(timezone.utc).isoformat()
        log_line = f"{timestamp} {message}\n"

        try:
            with open(ALERT_LOG, 'a') as f:
                f.write(log_line)
            logger.warning(f"ALERT: {message}")
        except Exception as e:
            logger.error(f"Failed to write alert: {e}")

    def export_metrics(self, format: str = "json") -> str:
        """
        Export provider metrics in specified format.

        Args:
            format: Export format (json, prometheus)

        Returns:
            Formatted metrics string
        """
        all_metrics = self.get_all_provider_metrics()

        if format == "json":
            return json.dumps(
                {k: asdict(v) for k, v in all_metrics.items()},
                indent=2
            )
        elif format == "prometheus":
            return self._export_prometheus(all_metrics)
        else:
            raise ValueError(f"Unknown export format: {format}")

    def _export_prometheus(self, metrics: Dict[str, ProviderMetrics]) -> str:
        """
        Export metrics in Prometheus format.

        Args:
            metrics: Provider metrics dict

        Returns:
            Prometheus-formatted metrics string
        """
        lines = []

        for provider, pm in metrics.items():
            # Provider request metrics
            lines.append(f'provider_requests_total{{provider="{provider}"}} {pm.total_requests}')
            lines.append(f'provider_requests_success_total{{provider="{provider}"}} {pm.successful_requests}')
            lines.append(f'provider_requests_failed_total{{provider="{provider}"}} {pm.failed_requests}')

            # Provider latency metrics
            lines.append(f'provider_latency_avg_ms{{provider="{provider}"}} {pm.avg_latency_ms}')
            lines.append(f'provider_latency_p50_ms{{provider="{provider}"}} {pm.p50_latency_ms}')
            lines.append(f'provider_latency_p95_ms{{provider="{provider}"}} {pm.p95_latency_ms}')
            lines.append(f'provider_latency_p99_ms{{provider="{provider}"}} {pm.p99_latency_ms}')

            # Provider rate metrics
            lines.append(f'provider_success_rate{{provider="{provider}"}} {pm.success_rate}')
            lines.append(f'provider_error_rate{{provider="{provider}"}} {pm.error_rate}')

            # Provider cost metrics
            lines.append(f'provider_cost_total_usd{{provider="{provider}"}} {pm.total_cost_usd}')

            # Provider health metrics
            health = self.check_provider_health(provider)
            lines.append(f'provider_healthy{{provider="{provider}"}} {1 if health.healthy else 0}')
            lines.append(f'provider_rate_limited{{provider="{provider}"}} {1 if health.rate_limited else 0}')

            # Error type metrics
            for error_type, count in pm.error_types.items():
                safe_error_type = error_type.replace('"', '\\"')
                lines.append(f'provider_errors_total{{provider="{provider}",error_type="{safe_error_type}"}} {count}')

        return '\n'.join(lines)

    def cleanup_old_metrics(self) -> None:
        """Remove metrics older than retention period."""
        retention_hours = self.config.get("retention_hours", 24)
        cutoff = datetime.now(timezone.utc) - timedelta(hours=retention_hours)

        for provider, data in self.provider_data.items():
            # Filter out old timestamps
            valid_indices = [
                i for i, ts in enumerate(data["timestamps"])
                if datetime.fromisoformat(ts) >= cutoff
            ]

            if valid_indices:
                data["latencies"] = [data["latencies"][i] for i in valid_indices]
                data["costs"] = [data["costs"][i] for i in valid_indices]
                data["timestamps"] = [data["timestamps"][i] for i in valid_indices]
            else:
                # Clear all data if nothing is recent
                data["latencies"] = []
                data["costs"] = []
                data["timestamps"] = []

        self._save_metrics()
        logger.info("Cleaned up old metrics")


def main():
    """CLI interface for Provider Observability."""
    import argparse

    parser = argparse.ArgumentParser(description="Provider Observability CLI")
    subparsers = parser.add_subparsers(dest='command', help='Available commands')

    # metrics command
    metrics_parser = subparsers.add_parser('metrics', help='Get provider metrics')
    metrics_parser.add_argument('--provider', help='Filter by provider')
    metrics_parser.add_argument('--format', default='json', choices=['json', 'prometheus'], help='Export format')

    # health command
    health_parser = subparsers.add_parser('health', help='Get provider health status')
    health_parser.add_argument('--provider', help='Filter by provider')

    # simulate command (for testing)
    simulate_parser = subparsers.add_parser('simulate', help='Simulate provider invocations')
    simulate_parser.add_argument('provider', help='Provider name')
    simulate_parser.add_argument('count', type=int, help='Number of invocations to simulate')

    # cleanup command
    cleanup_parser = subparsers.add_parser('cleanup', help='Clean up old metrics')

    args = parser.parse_args()

    obs = ProviderObservability()

    if args.command == 'metrics':
        if args.provider:
            metrics = obs.get_provider_metrics(args.provider)
            if metrics:
                print(json.dumps(asdict(metrics), indent=2))
            else:
                print(f"No metrics found for provider: {args.provider}")
        else:
            print(obs.export_metrics(args.format))

    elif args.command == 'health':
        if args.provider:
            health = obs.check_provider_health(args.provider)
            print(json.dumps(asdict(health), indent=2))
        else:
            health_status = obs.get_all_health_status()
            print(json.dumps({k: asdict(v) for k, v in health_status.items()}, indent=2))

    elif args.command == 'simulate':
        # Simulate invocations for testing
        import random

        for i in range(args.count):
            success = random.random() > 0.1  # 90% success rate
            latency = random.uniform(100, 2000)  # 100-2000ms latency
            cost = random.uniform(0.001, 0.1)  # 0.001-0.1 USD cost
            error_type = None if success else random.choice(["timeout", "rate_limit", "api_error"])

            obs.record_invocation(
                provider=args.provider,
                model="test-model",
                success=success,
                latency_ms=latency,
                cost_usd=cost,
                error_type=error_type
            )

        print(f"Simulated {args.count} invocations for {args.provider}")

        # Show resulting metrics
        metrics = obs.get_provider_metrics(args.provider)
        if metrics:
            print(f"Success rate: {metrics.success_rate:.2%}")
            print(f"Avg latency: {metrics.avg_latency_ms:.2f}ms")
            print(f"Total cost: ${metrics.total_cost_usd:.4f}")

    elif args.command == 'cleanup':
        obs.cleanup_old_metrics()
        print("Old metrics cleaned up")

    else:
        parser.print_help()


if __name__ == "__main__":
    main()