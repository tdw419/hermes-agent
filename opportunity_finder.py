#!/usr/bin/env python3
"""
Opportunity Finder Integration - Analyze system data to generate improvement opportunities.
Part of Eager Hermes Architecture Phase 7.1: Advanced Agent Patterns.
"""

import json
import logging
import re
from datetime import datetime, UTC
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from collections import Counter, defaultdict
import hashlib

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Constants
STATE_DIR = Path.home() / ".hermes" / "eager-state"
OPPORTUNITY_LOG_FILE = STATE_DIR / "opportunity_log.json"
SESSION_LOGS_DIR = STATE_DIR / "session_logs"
ERROR_LOG_FILE = STATE_DIR / "error_reports.json"
TELEMETRY_FILE = STATE_DIR / "telemetry.json"


class OpportunityFinder:
    """
    Analyzes system data (session logs, error reports, telemetry) to generate
    feature specs, bug reports, and optimization tasks automatically.
    """

    def __init__(self, state_dir: Optional[Path] = None):
        """
        Initialize Opportunity Finder.

        Args:
            state_dir: Optional path to state directory
        """
        self.state_dir = state_dir or STATE_DIR
        self.opportunity_log_file = self.state_dir / "opportunity_log.json"
        self.session_logs_dir = self.state_dir / "session_logs"
        self.error_log_file = self.state_dir / "error_reports.json"
        self.telemetry_file = self.state_dir / "telemetry.json"

        # Create directories if they don't exist
        self.session_logs_dir.mkdir(parents=True, exist_ok=True)

        # Initialize data structures
        self.opportunities = self._load_opportunities()
        self.session_logs = self._load_session_logs()
        self.error_reports = self._load_error_reports()
        self.telemetry = self._load_telemetry()

        logger.info("Opportunity Finder initialized")

    def _load_opportunities(self) -> List[Dict[str, Any]]:
        """Load existing opportunities from log file."""
        if not self.opportunity_log_file.exists():
            return []

        try:
            with open(self.opportunity_log_file, 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to load opportunities: {e}")
            return []

    def _save_opportunities(self) -> None:
        """Save opportunities to log file atomically."""
        try:
            temp_file = self.opportunity_log_file.with_suffix('.tmp')
            with open(temp_file, 'w') as f:
                json.dump(self.opportunities, f, indent=2)
            temp_file.rename(self.opportunity_log_file)
        except Exception as e:
            logger.error(f"Failed to save opportunities: {e}")

    def _load_session_logs(self) -> List[Dict[str, Any]]:
        """Load session logs from directory."""
        logs = []

        if not self.session_logs_dir.exists():
            return logs

        try:
            for log_file in self.session_logs_dir.glob("*.json"):
                try:
                    with open(log_file, 'r') as f:
                        logs.append(json.load(f))
                except Exception as e:
                    logger.warning(f"Failed to load session log {log_file}: {e}")

        except Exception as e:
            logger.error(f"Failed to load session logs: {e}")

        return logs

    def _load_error_reports(self) -> List[Dict[str, Any]]:
        """Load error reports from file."""
        if not self.error_log_file.exists():
            return []

        try:
            with open(self.error_log_file, 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to load error reports: {e}")
            return []

    def _load_telemetry(self) -> Dict[str, Any]:
        """Load telemetry data from file."""
        if not self.telemetry_file.exists():
            return {}

        try:
            with open(self.telemetry_file, 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to load telemetry: {e}")
            return {}

    def analyze_session_logs(self) -> List[Dict[str, Any]]:
        """
        Analyze session logs to identify patterns and improvement opportunities.

        Returns:
            List of opportunity dictionaries
        """
        opportunities = []

        # Pattern 1: Identify frequently failed tasks
        failed_tasks = self._find_frequently_failed_tasks()
        for task_id, count in failed_tasks.items():
            if count >= 2:  # Threshold for recurring failures
                opportunities.append({
                    "type": "bug_report",
                    "source": "session_logs",
                    "severity": "high" if count >= 4 else "medium",
                    "task_id": task_id,
                    "failure_count": count,
                    "title": f"Recurring failure in task {task_id}",
                    "description": f"Task {task_id} has failed {count} times. Needs investigation.",
                    "suggested_priority": 1 if count >= 4 else 2,
                    "timestamp": datetime.utcnow().isoformat()
                })

        # Pattern 2: Identify long-running tasks
        long_tasks = self._find_long_running_tasks()
        for task_id, duration in long_tasks:
            opportunities.append({
                "type": "optimization",
                "source": "session_logs",
                "severity": "low",
                "task_id": task_id,
                "duration_seconds": duration,
                "title": f"Long-running task {task_id}",
                "description": f"Task {task_id} took {duration} seconds. Consider optimization.",
                "suggested_priority": 3,
                "timestamp": datetime.utcnow().isoformat()
            })

        # Pattern 3: Identify frequently requested features (user requests)
        feature_requests = self._find_feature_requests()
        for feature, count in feature_requests.items():
            if count >= 2:
                opportunities.append({
                    "type": "feature_spec",
                    "source": "session_logs",
                    "severity": "medium",
                    "feature_name": feature,
                    "request_count": count,
                    "title": f"Feature request: {feature}",
                    "description": f"Feature '{feature}' has been requested {count} times.",
                    "suggested_priority": 2,
                    "timestamp": datetime.utcnow().isoformat()
                })

        logger.info(f"Found {len(opportunities)} opportunities from session logs")
        return opportunities

    def _find_frequently_failed_tasks(self) -> Counter:
        """Find tasks that fail repeatedly."""
        failed_tasks = Counter()

        for log in self.session_logs:
            for task in log.get("tasks", []):
                if task.get("status") == "FAILED":
                    task_id = task.get("task_id", "unknown")
                    failed_tasks[task_id] += 1

        return failed_tasks

    def _find_long_running_tasks(self) -> List[Tuple[str, int]]:
        """Find tasks that take longer than 5 minutes."""
        long_tasks = []

        for log in self.session_logs:
            for task in log.get("tasks", []):
                if task.get("status") == "COMPLETED":
                    duration = task.get("duration_seconds", 0)
                    task_id = task.get("task_id", "unknown")

                    if duration > 300:  # 5 minutes
                        long_tasks.append((task_id, duration))

        # Sort by duration descending
        long_tasks.sort(key=lambda x: x[1], reverse=True)
        return long_tasks[:10]  # Top 10

    def _find_feature_requests(self) -> Counter:
        """Find frequently requested features from user interactions."""
        feature_requests = Counter()

        # Pattern matching for feature requests
        feature_patterns = [
            r"I wish (?:it|the system) (?:could|would) (.+)",
            r"Can you add (.+)",
            r"Need a feature for (.+)",
            r"It would be great if (.+)",
            r"Add support for (.+)"
        ]

        for log in self.session_logs:
            user_messages = log.get("user_messages", [])

            for message in user_messages:
                message_lower = message.lower()

                for pattern in feature_patterns:
                    match = re.search(pattern, message_lower, re.IGNORECASE)
                    if match:
                        feature = match.group(1).strip()
                        # Normalize feature name
                        feature_normalized = feature.lower().replace(".", "")
                        feature_requests[feature_normalized] += 1

        return feature_requests

    def analyze_error_reports(self) -> List[Dict[str, Any]]:
        """
        Analyze error reports to identify bugs and improvement opportunities.

        Returns:
            List of opportunity dictionaries
        """
        opportunities = []

        # Pattern 1: Group similar errors
        error_groups = self._group_similar_errors()

        for error_signature, errors in error_groups.items():
            if len(errors) >= 2:
                # Categorize error severity
                severity = "critical" if any(e.get("critical", False) for e in errors) else "high"

                opportunities.append({
                    "type": "bug_report",
                    "source": "error_reports",
                    "severity": severity,
                    "error_signature": error_signature,
                    "error_count": len(errors),
                    "title": f"Recurring error: {error_signature}",
                    "description": f"Error '{error_signature}' has occurred {len(errors)} times.\nSample error: {errors[0].get('message', 'N/A')}",
                    "suggested_priority": 1 if severity == "critical" else 2,
                    "sample_errors": errors[:3],  # Include up to 3 sample errors
                    "timestamp": datetime.utcnow().isoformat()
                })

        # Pattern 2: Identify security-related errors
        security_errors = self._find_security_errors()

        for error in security_errors:
            opportunities.append({
                "type": "bug_report",
                "source": "error_reports",
                "severity": "critical",
                "title": f"Security issue: {error.get('type', 'Unknown')}",
                "description": f"Security-related error detected: {error.get('message', 'N/A')}",
                "suggested_priority": 0,  # Highest priority
                "error_details": error,
                "timestamp": datetime.utcnow().isoformat()
            })

        logger.info(f"Found {len(opportunities)} opportunities from error reports")
        return opportunities

    def _group_similar_errors(self) -> Dict[str, List[Dict[str, Any]]]:
        """Group similar errors together."""
        error_groups = defaultdict(list)

        for error in self.error_reports:
            # Create error signature (hash of error type and stack trace pattern)
            error_type = error.get("type", "unknown")
            message = error.get("message", "")
            traceback = error.get("traceback", "")

            # Extract common patterns from traceback
            traceback_lines = traceback.split("\n") if traceback else []
            relevant_lines = [line for line in traceback_lines if "File" in line or "Error" in line]

            signature_content = f"{error_type}:{message}:{':'.join(relevant_lines[:3])}"
            signature = hashlib.md5(signature_content.encode()).hexdigest()[:8]

            error_groups[signature].append(error)

        return error_groups

    def _find_security_errors(self) -> List[Dict[str, Any]]:
        """Find security-related errors."""
        security_errors = []

        security_keywords = [
            "permission denied", "unauthorized", "access denied",
            "authentication", "sql injection", "xss", "csrf",
            "security", "vulnerability", "exploit"
        ]

        for error in self.error_reports:
            message = error.get("message", "").lower()
            traceback = error.get("traceback", "").lower()

            if any(keyword in message or keyword in traceback for keyword in security_keywords):
                security_errors.append(error)

        return security_errors

    def analyze_telemetry(self) -> List[Dict[str, Any]]:
        """
        Analyze telemetry data to identify performance issues and optimization opportunities.

        Returns:
            List of opportunity dictionaries
        """
        opportunities = []

        if not self.telemetry:
            return opportunities

        # Pattern 1: High latency issues
        latency_data = self.telemetry.get("latency", {})
        if latency_data:
            avg_latency = latency_data.get("avg", 0)
            p95_latency = latency_data.get("p95", 0)

            if avg_latency > 5000:  # 5 seconds
                opportunities.append({
                    "type": "optimization",
                    "source": "telemetry",
                    "severity": "high" if avg_latency > 10000 else "medium",
                    "title": "High average latency detected",
                    "description": f"Average latency is {avg_latency:.1f}ms (P95: {p95_latency:.1f}ms). Consider optimization.",
                    "suggested_priority": 2,
                    "metrics": latency_data,
                    "timestamp": datetime.utcnow().isoformat()
                })

        # Pattern 2: High error rate
        error_rate = self.telemetry.get("error_rate", 0)
        if error_rate > 0.1:  # 10% error rate
            opportunities.append({
                "type": "bug_report",
                "source": "telemetry",
                "severity": "critical" if error_rate > 0.2 else "high",
                "title": "High error rate detected",
                "description": f"Error rate is {error_rate:.1%}. Immediate attention required.",
                "suggested_priority": 1 if error_rate > 0.2 else 2,
                "error_rate": error_rate,
                "timestamp": datetime.utcnow().isoformat()
            })

        # Pattern 3: Resource utilization issues
        resources = self.telemetry.get("resources", {})
        if resources:
            cpu_usage = resources.get("cpu_percent", 0)
            memory_usage = resources.get("memory_percent", 0)

            if cpu_usage > 80:
                opportunities.append({
                    "type": "optimization",
                    "source": "telemetry",
                    "severity": "medium",
                    "title": "High CPU usage",
                    "description": f"CPU usage is {cpu_usage:.1f}%. Consider optimization or scaling.",
                    "suggested_priority": 3,
                    "cpu_usage": cpu_usage,
                    "timestamp": datetime.utcnow().isoformat()
                })

            if memory_usage > 80:
                opportunities.append({
                    "type": "optimization",
                    "source": "telemetry",
                    "severity": "medium",
                    "title": "High memory usage",
                    "description": f"Memory usage is {memory_usage:.1f}%. Consider optimization or scaling.",
                    "suggested_priority": 3,
                    "memory_usage": memory_usage,
                    "timestamp": datetime.utcnow().isoformat()
                })

        logger.info(f"Found {len(opportunities)} opportunities from telemetry")
        return opportunities

    def find_all_opportunities(self) -> List[Dict[str, Any]]:
        """
        Run all analysis methods to find opportunities.

        Returns:
            List of all opportunity dictionaries, sorted by priority
        """
        all_opportunities = []

        # Run all analysis methods
        all_opportunities.extend(self.analyze_session_logs())
        all_opportunities.extend(self.analyze_error_reports())
        all_opportunities.extend(self.analyze_telemetry())

        # Deduplicate opportunities
        deduplicated = self._deduplicate_opportunities(all_opportunities)

        # Sort by suggested priority (lower = higher priority)
        deduplicated.sort(key=lambda x: x.get("suggested_priority", 99))

        logger.info(f"Found {len(deduplicated)} total opportunities")
        return deduplicated

    def _deduplicate_opportunities(self, opportunities: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Remove duplicate opportunities based on title and type."""
        seen = set()
        deduplicated = []

        for opp in opportunities:
            # Create signature for deduplication
            signature = f"{opp.get('type')}:{opp.get('title')}:{opp.get('task_id', 'N/A')}"

            if signature not in seen:
                seen.add(signature)
                deduplicated.append(opp)

        return deduplicated

    def generate_task_from_opportunity(self, opportunity: Dict[str, Any]) -> Dict[str, Any]:
        """
        Convert an opportunity into a task definition for the task queue.

        Args:
            opportunity: Opportunity dictionary

        Returns:
            Task dictionary compatible with task_queue.md format
        """
        opp_type = opportunity.get("type", "bug_fix")
        opp_severity = opportunity.get("severity", "medium")

        # Map opportunity type to task type
        type_mapping = {
            "bug_report": "bug_fix",
            "feature_spec": "planning",
            "optimization": "refactoring"
        }

        task_type = type_mapping.get(opp_type, "code_generation")

        # Map severity to priority (lower = higher priority)
        priority_mapping = {
            "critical": 1,
            "high": 2,
            "medium": 3,
            "low": 4
        }

        priority = priority_mapping.get(opp_severity, 3)

        # Generate task ID
        task_count = len(self.opportunities) + 1
        task_id = f"TASK_{task_count:03d}"

        # Build task description
        description = opportunity.get("description", opportunity.get("title", "No description"))
        if opportunity.get("source"):
            description += f"\n\nSource: {opportunity['source']}"

        # Build test command based on task type
        test_command = self._generate_test_command(task_type, opportunity)

        return {
            "id": task_id,
            "priority": priority,
            "type": task_type,
            "description": description,
            "source_opportunity": opportunity,
            "dependencies": [],
            "receipt_criteria": f"{opp_type} addressed and verified",
            "test_command": test_command,
            "auto_generated": True,
            "created": datetime.utcnow().isoformat()
        }

    def _generate_test_command(self, task_type: str, opportunity: Dict[str, Any]) -> str:
        """Generate appropriate test command based on task type."""
        # For now, return a basic validation command
        # In production, this would be more sophisticated

        if task_type == "bug_fix":
            # For bug fixes, run existing tests
            return "python3 -m pytest -xvs"

        elif task_type == "refactoring":
            # For refactoring, run tests and linter
            return "python3 -m pytest -xvs && python3 -m pylint --errors-only ."

        elif task_type == "planning":
            # For planning tasks, no automated test
            return "echo 'Planning task - manual verification required'"

        else:
            return "python3 -m pytest -xvs"

    def add_opportunities_to_queue(self, max_tasks: int = 5) -> int:
        """
        Find opportunities and automatically add them to the task queue.

        Args:
            max_tasks: Maximum number of tasks to add

        Returns:
            Number of tasks added
        """
        # Find all opportunities
        opportunities = self.find_all_opportunities()

        if not opportunities:
            logger.info("No opportunities found")
            return 0

        # Take top N opportunities
        top_opportunities = opportunities[:max_tasks]

        # Convert to tasks
        tasks_added = 0
        for opp in top_opportunities:
            task = self.generate_task_from_opportunity(opp)

            # Add to opportunities log
            self.opportunities.append({
                "opportunity": opp,
                "task": task,
                "timestamp": datetime.utcnow().isoformat()
            })

            logger.info(f"Generated task {task['id']}: {task['description'][:50]}...")
            tasks_added += 1

        # Save opportunities
        self._save_opportunities()

        logger.info(f"Added {tasks_added} tasks to opportunity log")
        return tasks_added

    def get_opportunity_report(self) -> Dict[str, Any]:
        """
        Generate a comprehensive report of all opportunities.

        Returns:
            Dictionary with opportunity statistics and details
        """
        # Group opportunities by type
        by_type = defaultdict(list)
        for entry in self.opportunities:
            opp_type = entry["opportunity"].get("type", "unknown")
            by_type[opp_type].append(entry)

        # Group opportunities by severity
        by_severity = defaultdict(list)
        for entry in self.opportunities:
            severity = entry["opportunity"].get("severity", "unknown")
            by_severity[severity].append(entry)

        # Count by source
        by_source = Counter()
        for entry in self.opportunities:
            source = entry["opportunity"].get("source", "unknown")
            by_source[source] += 1

        return {
            "total_opportunities": len(self.opportunities),
            "by_type": {k: len(v) for k, v in by_type.items()},
            "by_severity": {k: len(v) for k, v in by_severity.items()},
            "by_source": dict(by_source),
            "recent_opportunities": self.opportunities[-10:] if self.opportunities else [],
            "generated_at": datetime.utcnow().isoformat()
        }


def main():
    """CLI interface for Opportunity Finder."""
    import argparse

    parser = argparse.ArgumentParser(description="Opportunity Finder CLI")
    subparsers = parser.add_subparsers(dest='command', help='Available commands')

    # analyze command
    analyze_parser = subparsers.add_parser('analyze', help='Find all opportunities')
    analyze_parser.add_argument('--max-tasks', type=int, default=5,
                                 help='Maximum tasks to generate')

    # report command
    report_parser = subparsers.add_parser('report', help='Generate opportunity report')

    # tasks command
    tasks_parser = subparsers.add_parser('tasks', help='List generated tasks')
    tasks_parser.add_argument('--format', choices=['json', 'table'], default='table',
                               help='Output format')

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    try:
        finder = OpportunityFinder()

        if args.command == 'analyze':
            # Find opportunities and add to queue
            tasks_added = finder.add_opportunities_to_queue(max_tasks=args.max_tasks)

            if tasks_added > 0:
                print(f"✓ Generated {tasks_added} tasks from opportunities")
            else:
                print("No opportunities found")

        elif args.command == 'report':
            # Generate report
            report = finder.get_opportunity_report()

            print("\n" + "=" * 70)
            print("OPPORTUNITY FINDER REPORT")
            print("=" * 70)
            print(f"Total opportunities: {report['total_opportunities']}")
            print(f"\nBy type:")
            for opp_type, count in report['by_type'].items():
                print(f"  - {opp_type}: {count}")
            print(f"\nBy severity:")
            for severity, count in report['by_severity'].items():
                print(f"  - {severity}: {count}")
            print(f"\nBy source:")
            for source, count in report['by_source'].items():
                print(f"  - {source}: {count}")
            print("=" * 70)

        elif args.command == 'tasks':
            # List generated tasks
            if args.format == 'json':
                print(json.dumps([e["task"] for e in finder.opportunities], indent=2))
            else:
                # Table format
                print("\nGenerated Tasks:")
                print("-" * 70)

                for entry in finder.opportunities:
                    task = entry["task"]
                    opp = entry["opportunity"]

                    print(f"\nID: {task['id']}")
                    print(f"Type: {task['type']}")
                    print(f"Priority: {task['priority']}")
                    print(f"Title: {opp.get('title', 'N/A')}")
                    print(f"Source: {opp.get('source', 'N/A')}")
                    print(f"Severity: {opp.get('severity', 'N/A')}")
                    print(f"Description: {task['description'][:100]}...")

        else:
            parser.print_help()

    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()