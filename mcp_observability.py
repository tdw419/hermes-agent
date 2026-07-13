#!/usr/bin/env python3
"""
MCP Observability - Lightweight metrics collection and alerting.
Part of Eager Hermes Architecture Phase 6: Model-Agnostic MCP Integration.

Simple, self-contained system using JSON files for metrics storage.
No external dependencies - just Python stdlib.
"""

import json
import logging
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, TypedDict

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Constants
STATE_DIR = Path.home() / ".hermes" / "eager-state"
METRICS_FILE = STATE_DIR / "metrics.json"
ALERTS_LOG = STATE_DIR / "alerts.log"
METRICS_HISTORY_DIR = STATE_DIR / "metrics_history"


class MetricRecord(TypedDict):
    """Single metric record."""
    timestamp: str
    provider: str
    model: str
    success: bool
    latency_ms: float
    input_tokens: Optional[int]
    output_tokens: Optional[int]
    error_type: Optional[str]


class ProviderMetrics(TypedDict):
    """Aggregated metrics for a provider."""
    total_requests: int
    successful_requests: int
    failed_requests: int
    total_latency_ms: float
    avg_latency_ms: float
    p50_latency_ms: float
    p95_latency_ms: float
    p99_latency_ms: float
    error_counts: Dict[str, int]


class AlertThresholds(TypedDict):
    """Alert configuration thresholds."""
    max_latency_ms: float
    min_success_rate: float  # 0.0 to 1.0
    max_error_rate: float  # 0.0 to 1.0


class MetricsManager:
    """Manages metrics collection, aggregation, and storage."""

    def __init__(self, config_path: Optional[Path] = None):
        """
        Initialize MetricsManager.

        Args:
            config_path: Optional path to configuration file
        """
        self.config_path = config_path or STATE_DIR / "observability_config.json"
        self.config = self._load_config()
        self.metrics_file = METRICS_FILE
        self.alerts_log = ALERTS_LOG
        self.metrics_history_dir = METRICS_HISTORY_DIR

        # Ensure directories exist
        self.metrics_file.parent.mkdir(parents=True, exist_ok=True)
        self.metrics_history_dir.mkdir(parents=True, exist_ok=True)

    def _load_config(self) -> Dict[str, Any]:
        """Load observability configuration."""
        default_config = {
            "retention_days": 30,
            "sample_size": 100,  # Number of samples to keep for percentile calculation
            "alert_thresholds": {
                "max_latency_ms": 5000.0,
                "min_success_rate": 0.90,
                "max_error_rate": 0.10
            },
            "alert_cooldown_seconds": 300  # Don't alert more often than this
        }

        if not self.config_path.exists():
            self._save_config(default_config)
            return default_config

        try:
            content = self.config_path.read_text()
            return json.loads(content)
        except Exception as e:
            logger.error(f"Failed to load observability config: {e}")
            return default_config

    def _save_config(self, config: Dict[str, Any]) -> None:
        """Save observability configuration."""
        try:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            self.config_path.write_text(json.dumps(config, indent=2))
        except Exception as e:
            logger.error(f"Failed to save observability config: {e}")

    def load_metrics(self) -> Dict[str, Any]:
        """
        Load metrics from file.

        Returns:
            Dict with metrics data
        """
        if not self.metrics_file.exists():
            return {
                "records": [],
                "provider_metrics": {},
                "last_updated": None
            }

        try:
            content = self.metrics_file.read_text()
            return json.loads(content)
        except Exception as e:
            logger.error(f"Failed to load metrics: {e}")
            return {"records": [], "provider_metrics": {}, "last_updated": None}

    def save_metrics(self, metrics: Dict[str, Any]) -> None:
        """Save metrics to file."""
        try:
            metrics["last_updated"] = datetime.now(timezone.utc).isoformat()
            self.metrics_file.write_text(json.dumps(metrics, indent=2))
        except Exception as e:
            logger.error(f"Failed to save metrics: {e}")

    def record_invocation(
        self,
        provider: str,
        model: str,
        success: bool,
        latency_ms: float,
        input_tokens: Optional[int] = None,
        output_tokens: Optional[int] = None,
        error_type: Optional[str] = None
    ) -> None:
        """
        Record a model invocation metric.

        Args:
            provider: Provider name
            model: Model name
            success: Whether invocation succeeded
            latency_ms: Request latency in milliseconds
            input_tokens: Input token count
            output_tokens: Output token count
            error_type: Type of error (if failed)
        """
        metrics = self.load_metrics()

        record: MetricRecord = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "provider": provider,
            "model": model,
            "success": success,
            "latency_ms": latency_ms,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "error_type": error_type
        }

        metrics["records"].append(record)

        # Keep only recent records (last N for percentile calculation)
        sample_size = self.config.get("sample_size", 100)
        if len(metrics["records"]) > sample_size * 2:  # Keep extra for rotation
            metrics["records"] = metrics["records"][-sample_size:]

        # Re-aggregate metrics
        metrics["provider_metrics"] = self._aggregate_metrics(metrics["records"])

        self.save_metrics(metrics)

        # Check alert thresholds
        self._check_alerts(metrics)

    def _aggregate_metrics(self, records: List[MetricRecord]) -> Dict[str, ProviderMetrics]:
        """
        Aggregate metrics by provider.

        Args:
            records: List of metric records

        Returns:
            Dict mapping provider names to ProviderMetrics
        """
        provider_data = defaultdict(lambda: {
            "latencies": [],
            "errors": defaultdict(int)
        })

        # Collect data
        for record in records:
            provider = record["provider"]
            provider_data[provider]["latencies"].append(record["latency_ms"])
            if record["error_type"]:
                provider_data[provider]["errors"][record["error_type"]] += 1

        # Calculate aggregated metrics
        result = {}
        for provider, data in provider_data.items():
            latencies = data["latencies"]
            error_counts = dict(data["errors"])

            total = len(latencies)
            successful = sum(1 for r in records if r["provider"] == provider and r["success"])
            failed = total - successful

            total_latency = sum(latencies)
            avg_latency = total_latency / total if total > 0 else 0

            # Calculate percentiles
            sorted_latencies = sorted(latencies)
            p50 = self._percentile(sorted_latencies, 50) if latencies else 0
            p95 = self._percentile(sorted_latencies, 95) if latencies else 0
            p99 = self._percentile(sorted_latencies, 99) if latencies else 0

            result[provider] = {
                "total_requests": total,
                "successful_requests": successful,
                "failed_requests": failed,
                "total_latency_ms": total_latency,
                "avg_latency_ms": round(avg_latency, 2),
                "p50_latency_ms": round(p50, 2),
                "p95_latency_ms": round(p95, 2),
                "p99_latency_ms": round(p99, 2),
                "error_counts": error_counts
            }

        return result

    @staticmethod
    def _percentile(sorted_list: List[float], percentile: int) -> float:
        """Calculate percentile value."""
        if not sorted_list:
            return 0.0

        index = int((percentile / 100) * len(sorted_list))
        return sorted_list[min(index, len(sorted_list) - 1)]

    def _check_alerts(self, metrics: Dict[str, Any]) -> None:
        """
        Check if any alert thresholds are exceeded.

        Args:
            metrics: Current metrics data
        """
        thresholds = self.config.get("alert_thresholds", {})
        max_latency = thresholds.get("max_latency_ms", 5000.0)
        min_success_rate = thresholds.get("min_success_rate", 0.90)
        max_error_rate = thresholds.get("max_error_rate", 0.10)

        provider_metrics = metrics.get("provider_metrics", {})

        for provider, pmetrics in provider_metrics.items():
            # Check latency
            avg_latency = pmetrics.get("avg_latency_ms", 0)
            if avg_latency > max_latency:
                self._log_alert(
                    f"HIGH LATENCY: {provider} avg latency {avg_latency:.2f}ms exceeds threshold {max_latency}ms"
                )

            # Check success rate
            total = pmetrics.get("total_requests", 0)
            successful = pmetrics.get("successful_requests", 0)
            if total > 0:
                success_rate = successful / total
                if success_rate < min_success_rate:
                    self._log_alert(
                        f"LOW SUCCESS RATE: {provider} success rate {success_rate:.2%} below threshold {min_success_rate:.2%}"
                    )

                # Check error rate
                error_rate = 1.0 - success_rate
                if error_rate > max_error_rate:
                    self._log_alert(
                        f"HIGH ERROR RATE: {provider} error rate {error_rate:.2%} exceeds threshold {max_error_rate:.2%}"
                    )

    def _log_alert(self, message: str) -> None:
        """
        Log an alert to the alerts log file.

        Args:
            message: Alert message
        """
        timestamp = datetime.now(timezone.utc).isoformat()
        log_line = f"{timestamp} {message}\n"

        try:
            with open(self.alerts_log, 'a') as f:
                f.write(log_line)

            # Also log to standard logging
            logger.warning(f"ALERT: {message}")
        except Exception as e:
            logger.error(f"Failed to write alert: {e}")

    def get_provider_summary(self, provider: Optional[str] = None) -> Dict[str, Any]:
        """
        Get metrics summary for a provider or all providers.

        Args:
            provider: Optional provider name

        Returns:
            Metrics summary
        """
        metrics = self.load_metrics()
        provider_metrics = metrics.get("provider_metrics", {})

        if provider:
            return provider_metrics.get(provider, {})

        return provider_metrics

    def get_recent_alerts(self, hours: int = 24) -> List[str]:
        """
        Get recent alerts from the alert log.

        Args:
            hours: Number of hours to look back

        Returns:
            List of alert messages
        """
        if not self.alerts_log.exists():
            return []

        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
        alerts = []

        try:
            with open(self.alerts_log, 'r') as f:
                for line in f:
                    if not line.strip():
                        continue

                    # Parse timestamp (ISO format at start of line)
                    try:
                        timestamp_str = line[:25]  # ISO format is ~25 chars
                        timestamp = datetime.fromisoformat(timestamp_str)

                        if timestamp >= cutoff:
                            alerts.append(line.strip())
                    except (ValueError, IndexError):
                        # If parsing fails, include the line anyway
                        alerts.append(line.strip())

        except Exception as e:
            logger.error(f"Failed to read alerts: {e}")

        return alerts

    def rotate_metrics(self) -> None:
        """
        Rotate metrics to history directory for long-term retention.
        Keeps current metrics file small and maintains history.
        """
        metrics = self.load_metrics()

        if not metrics.get("records"):
            return  # Nothing to rotate

        # Create history filename with date
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        history_file = self.metrics_history_dir / f"metrics_{today}.json"

        # Append to history file
        try:
            existing_history = {}
            if history_file.exists():
                existing_history = json.loads(history_file.read_text())

            existing_history["records"] = existing_history.get("records", [])
            existing_history["records"].extend(metrics["records"])

            history_file.write_text(json.dumps(existing_history, indent=2))
            logger.info(f"Rotated {len(metrics['records'])} records to {history_file}")

        except Exception as e:
            logger.error(f"Failed to rotate metrics: {e}")
            return

        # Clear current metrics records (keep aggregated metrics)
        metrics["records"] = []
        self.save_metrics(metrics)

    def cleanup_old_history(self) -> None:
        """Remove metrics history files older than retention period."""
        retention_days = self.config.get("retention_days", 30)
        cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)

        try:
            for history_file in self.metrics_history_dir.glob("metrics_*.json"):
                try:
                    # Extract date from filename
                    date_str = history_file.stem.split("_")[1]
                    file_date = datetime.strptime(date_str, "%Y-%m-%d")

                    if file_date < cutoff:
                        history_file.unlink()
                        logger.info(f"Removed old history file: {history_file}")

                except (ValueError, IndexError):
                    continue

        except Exception as e:
            logger.error(f"Failed to cleanup old history: {e}")


class AlertManager:
    """Manages alert configuration and log viewing."""

    def __init__(self, metrics_manager: Optional[MetricsManager] = None):
        """
        Initialize AlertManager.

        Args:
            metrics_manager: Optional MetricsManager instance
        """
        self.metrics_manager = metrics_manager or MetricsManager()

    def set_threshold(self, metric: str, value: float) -> None:
        """
        Set an alert threshold.

        Args:
            metric: Metric name (max_latency_ms, min_success_rate, max_error_rate)
            value: Threshold value
        """
        config = self.metrics_manager.config

        if "alert_thresholds" not in config:
            config["alert_thresholds"] = {}

        config["alert_thresholds"][metric] = value
        self.metrics_manager._save_config(config)

        logger.info(f"Set {metric} threshold to {value}")

    def get_thresholds(self) -> AlertThresholds:
        """Get current alert thresholds."""
        thresholds = self.metrics_manager.config.get("alert_thresholds", {})

        return AlertThresholds(
            max_latency_ms=thresholds.get("max_latency_ms", 5000.0),
            min_success_rate=thresholds.get("min_success_rate", 0.90),
            max_error_rate=thresholds.get("max_error_rate", 0.10)
        )

    def test_alerts(self) -> List[str]:
        """
        Test all alert conditions against current metrics.

        Returns:
            List of alert messages that would be triggered
        """
        metrics = self.metrics_manager.load_metrics()
        provider_metrics = metrics.get("provider_metrics", {})
        thresholds = self.metrics_manager.config.get("alert_thresholds", {})

        alerts = []

        for provider, pmetrics in provider_metrics.items():
            avg_latency = pmetrics.get("avg_latency_ms", 0)
            max_latency = thresholds.get("max_latency_ms", 5000.0)

            if avg_latency > max_latency:
                alerts.append(f"WARN: {provider} latency {avg_latency:.2f}ms > {max_latency}ms")

            total = pmetrics.get("total_requests", 0)
            successful = pmetrics.get("successful_requests", 0)

            if total > 0:
                success_rate = successful / total
                min_success = thresholds.get("min_success_rate", 0.90)

                if success_rate < min_success:
                    alerts.append(f"WARN: {provider} success rate {success_rate:.2%} < {min_success:.2%}")

                error_rate = 1.0 - success_rate
                max_error = thresholds.get("max_error_rate", 0.10)

                if error_rate > max_error:
                    alerts.append(f"WARN: {provider} error rate {error_rate:.2%} > {max_error:.2%}")

        return alerts


def main():
    """CLI interface for MCP Observability."""
    import argparse

    parser = argparse.ArgumentParser(description="MCP Observability CLI")
    subparsers = parser.add_subparsers(dest='command', help='Available commands')

    # view command
    view_parser = subparsers.add_parser('view', help='View metrics summary')
    view_parser.add_argument('--provider', help='Filter by provider')

    # alerts command
    alerts_parser = subparsers.add_parser('alerts', help='View recent alerts')
    alerts_parser.add_argument('--hours', type=int, default=24, help='Hours to look back')

    # set-threshold command
    threshold_parser = subparsers.add_parser('set-threshold', help='Set alert threshold')
    threshold_parser.add_argument('metric', choices=['max_latency_ms', 'min_success_rate', 'max_error_rate'])
    threshold_parser.add_argument('value', type=float, help='Threshold value')

    # get-thresholds command
    thresholds_parser = subparsers.add_parser('get-thresholds', help='Get current thresholds')

    # test-alerts command
    test_parser = subparsers.add_parser('test-alerts', help='Test alert conditions')

    # rotate command
    rotate_parser = subparsers.add_parser('rotate', help='Rotate metrics to history')

    # cleanup command
    cleanup_parser = subparsers.add_parser('cleanup', help='Cleanup old history files')

    args = parser.parse_args()

    metrics_manager = MetricsManager()
    alert_manager = AlertManager(metrics_manager)

    if args.command == 'view':
        summary = metrics_manager.get_provider_summary(args.provider)
        print(json.dumps(summary, indent=2))

    elif args.command == 'alerts':
        alerts = metrics_manager.get_recent_alerts(args.hours)
        if alerts:
            print(f"Recent alerts (last {args.hours} hours):")
            for alert in alerts:
                print(f"  {alert}")
        else:
            print(f"No alerts in the last {args.hours} hours.")

    elif args.command == 'set-threshold':
        alert_manager.set_threshold(args.metric, args.value)
        print(f"Set {args.metric} to {args.value}")

    elif args.command == 'get-thresholds':
        thresholds = alert_manager.get_thresholds()
        print(json.dumps(thresholds, indent=2))

    elif args.command == 'test-alerts':
        alerts = alert_manager.test_alerts()
        if alerts:
            print("Current alert conditions:")
            for alert in alerts:
                print(f"  {alert}")
        else:
            print("No alert conditions triggered.")

    elif args.command == 'rotate':
        metrics_manager.rotate_metrics()
        print("Metrics rotated to history.")

    elif args.command == 'cleanup':
        metrics_manager.cleanup_old_history()
        print("Old history files cleaned up.")

    else:
        parser.print_help()


if __name__ == "__main__":
    main()