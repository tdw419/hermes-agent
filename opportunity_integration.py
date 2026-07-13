#!/usr/bin/env python3
"""
Opportunity Integration - Auto-generate tasks from system analysis.
Part of Eager Hermes Architecture Phase 7.1: Advanced Agent Patterns.
"""

import json
import logging
import os
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Dict, List, Optional
from collections import Counter
import hashlib

# Import opportunity finder
try:
    from opportunity_finder import OpportunityFinder
    OPPORTUNITY_FINDER_AVAILABLE = True
    Opportunity = Dict  # Type alias
except ImportError:
    OPPORTUNITY_FINDER_AVAILABLE = False
    Opportunity = Dict  # Type alias
    logging.warning("opportunity_finder not available - running in standalone mode")

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Constants
STATE_DIR = Path.home() / ".hermes" / "eager-state"
TASK_QUEUE = STATE_DIR / "task_queue.md"
PROGRESS = STATE_DIR / "progress.txt"
OPPORTUNITY_LOG = STATE_DIR / "opportunity_log.json"
CONVERSION_LOG = STATE_DIR / "opportunity_conversion.json"
LAST_RUN_FILE = STATE_DIR / ".opportunity_last_run"


class OpportunityStats:
    """Statistics about opportunity processing."""

    def __init__(
        self,
        total_opportunities: int,
        tasks_generated: int,
        tasks_completed: int,
        conversion_rate: float,
        average_resolution_time_hours: float,
        pending_tasks: int
    ):
        self.total_opportunities = total_opportunities
        self.tasks_generated = tasks_generated
        self.tasks_completed = tasks_completed
        self.conversion_rate = conversion_rate
        self.average_resolution_time_hours = average_resolution_time_hours
        self.pending_tasks = pending_tasks

    def to_dict(self) -> Dict:
        """Convert to dictionary."""
        return {
            "total_opportunities": self.total_opportunities,
            "tasks_generated": self.tasks_generated,
            "tasks_completed": self.tasks_completed,
            "conversion_rate": self.conversion_rate,
            "average_resolution_time_hours": self.average_resolution_time_hours,
            "pending_tasks": self.pending_tasks
        }


class OpportunityIntegration:
    """
    Integrate opportunity finder with Eager Hermes autonomous system.

    Features:
    - Periodic opportunity discovery
    - Auto-generate tasks in task_queue.md
    - Prioritize based on impact and feasibility
    - Prevent duplicate opportunity generation
    - Track opportunity-to-task conversion rate
    - Provide feedback on opportunity resolution
    """

    def __init__(self, config_path: Optional[Path] = None):
        """
        Initialize Opportunity Integration.

        Args:
            config_path: Optional path to configuration file
        """
        self.state_dir = STATE_DIR
        self.task_queue = TASK_QUEUE
        self.progress = PROGRESS
        self.opportunity_log = OPPORTUNITY_LOG
        self.conversion_log = CONVERSION_LOG
        self.last_run_file = LAST_RUN_FILE

        # Initialize opportunity finder
        self.opportunity_finder = OpportunityFinder() if OPPORTUNITY_FINDER_AVAILABLE else None

        # Load conversion tracking
        self.conversion_data = self._load_conversion_data()

        logger.info("Opportunity Integration initialized")

    def _load_conversion_data(self) -> Dict:
        """Load opportunity-to-task conversion tracking data."""
        if not self.conversion_log.exists():
            return {}

        try:
            content = self.conversion_log.read_text()
            return json.loads(content)
        except Exception as e:
            logger.error(f"Failed to load conversion data: {e}")
            return {}

    def _save_conversion_data(self) -> None:
        """Save opportunity-to-task conversion tracking data."""
        try:
            self.conversion_log.parent.mkdir(parents=True, exist_ok=True)
            self.conversion_log.write_text(json.dumps(self.conversion_data, indent=2))
        except Exception as e:
            logger.error(f"Failed to save conversion data: {e}")

    def _get_last_run_time(self) -> datetime:
        """Get the last run time of the opportunity integration."""
        if not self.last_run_file.exists():
            return datetime.now(timezone.utc) - timedelta(hours=1)

        try:
            content = self.last_run_file.read_text().strip()
            return datetime.fromisoformat(content)
        except Exception as e:
            logger.warning(f"Failed to read last run time: {e}")
            return datetime.now(timezone.utc) - timedelta(hours=1)

    def _save_last_run_time(self) -> None:
        """Save the current run time."""
        try:
            current_time = datetime.now(timezone.utc).isoformat()
            self.last_run_file.write_text(current_time)
        except Exception as e:
            logger.error(f"Failed to save last run time: {e}")

    def _generate_opportunity_id(self, opportunity: Dict) -> str:
        """
        Generate a unique opportunity ID.

        Args:
            opportunity: Opportunity data

        Returns:
            Unique opportunity ID
        """
        content_str = f"{opportunity['type']}:{opportunity['title']}:{opportunity['description'][:100]}"
        hash_str = hashlib.md5(content_str.encode()).hexdigest()[:8]
        return f"OPP_{hash_str}"

    def _is_duplicate_opportunity(self, opportunity_id: str) -> bool:
        """
        Check if opportunity is a duplicate.

        Args:
            opportunity_id: Opportunity ID to check

        Returns:
            True if duplicate, False otherwise
        """
        if not self.opportunity_log.exists():
            return False

        try:
            content = self.opportunity_log.read_text()
            log_data = json.loads(content)

            # Check if opportunity ID exists
            for logged_opp in log_data.get("opportunities", []):
                if logged_opp.get("id") == opportunity_id:
                    # Check if it was recently logged (within 7 days)
                    logged_time = datetime.fromisoformat(logged_opp["created_at"])
                    if datetime.now(timezone.utc) - logged_time < timedelta(days=7):
                        return True

            return False

        except Exception as e:
            logger.error(f"Failed to check for duplicates: {e}")
            return False

    def _calculate_priority(self, opportunity: Dict) -> int:
        """
        Calculate task priority based on opportunity characteristics.

        Args:
            opportunity: Opportunity data

        Returns:
            Priority score (1-10, lower = higher priority)
        """
        impact_score = opportunity.get("impact_score", 5)
        feasibility_score = opportunity.get("feasibility_score", 5)

        # Calculate priority: lower value = higher priority
        # High impact + high feasibility = priority 1
        # Low impact + low feasibility = priority 10

        raw_priority = 10 - ((impact_score + feasibility_score) / 2)
        return max(1, min(10, int(raw_priority)))

    def _generate_task_id(self) -> str:
        """Generate next task ID in sequence."""
        progress_content = self.progress.read_text() if self.progress.exists() else ""

        # Extract existing task IDs
        import re
        existing_ids = []
        for line in progress_content.split('\n'):
            match = re.search(r'TASK_(\d+)', line)
            if match:
                existing_ids.append(int(match.group(1)))

        next_num = max(existing_ids) + 1 if existing_ids else 1
        return f"TASK_{next_num:03d}"

    def _add_task_to_queue(self, opportunity: Dict) -> str:
        """
        Add a task to the task queue based on an opportunity.

        Args:
            opportunity: Opportunity data

        Returns:
            Task ID
        """
        task_id = self._generate_task_id()
        priority = self._calculate_priority(opportunity)

        # Determine task type from opportunity type
        type_mapping = {
            "feature": "code_generation",
            "bug_fix": "bug_fix",
            "optimization": "refactoring",
            "improvement": "architecture",
            "documentation": "planning"
        }
        task_type = type_mapping.get(opportunity.get("type", "feature"), "code_generation")

        # Create task entry
        task_entry = f"""
### {task_id}
- **Priority**: {priority}
- **Type**: {task_type}
- **Description**: {opportunity['title']}: {opportunity['description']}
- **Dependencies**: None
- **Receipt Criteria**: Opportunity {opportunity.get('id', 'unknown')} resolved
- **Test Command**: `echo "Opportunity resolved"`
- **Created**: {datetime.now(timezone.utc).isoformat()}Z
- **Source**: OPP_{opportunity.get('id', 'unknown')}
"""

        # Append to task queue
        queue_content = self.task_queue.read_text() if self.task_queue.exists() else ""

        if "## Pending Tasks" in queue_content:
            queue_content = queue_content.replace(
                "## Pending Tasks",
                f"## Pending Tasks{task_entry}"
            )
        else:
            queue_content += f"\n## Pending Tasks{task_entry}"

        # Write atomically
        import tempfile
        with tempfile.NamedTemporaryFile(
            mode='w',
            dir=self.task_queue.parent,
            prefix=self.task_queue.name,
            delete=False
        ) as f:
            f.write(queue_content)
            temp_path = f.name

        os.rename(temp_path, self.task_queue)

        return task_id

    def _update_progress(self, task_id: str) -> None:
        """Add task to progress.txt as PENDING."""
        progress_content = self.progress.read_text() if self.progress.exists() else ""
        priority = 5  # Default priority

        # Extract priority from task queue
        if self.task_queue.exists():
            queue_content = self.task_queue.read_text()
            import re
            match = re.search(rf'### {task_id}.*?- \*\*Priority\*\*:\s*(\d+)', queue_content, re.DOTALL)
            if match:
                priority = int(match.group(1))

        new_line = f"\n{task_id}: PENDING priority={priority}"

        if "# Current State" in progress_content:
            progress_content = progress_content.replace("# Current State", f"# Current State{new_line}")
        else:
            progress_content = f"# Current State{new_line}"

        # Write atomically
        import tempfile
        with tempfile.NamedTemporaryFile(
            mode='w',
            dir=self.progress.parent,
            prefix=self.progress.name,
            delete=False
        ) as f:
            f.write(progress_content)
            temp_path = f.name

        os.rename(temp_path, self.progress)

    def _log_opportunity(self, opportunity: Opportunity, task_id: str) -> None:
        """Log opportunity and its generated task."""
        if not self.opportunity_log.exists():
            log_data = {"opportunities": []}
        else:
            log_data = json.loads(self.opportunity_log.read_text())

        log_entry = {
            "id": opportunity.get("id", "unknown"),
            "title": opportunity.get("title", ""),
            "type": opportunity.get("type", "unknown"),
            "task_id": task_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "impact_score": opportunity.get("impact_score", 0),
            "feasibility_score": opportunity.get("feasibility_score", 0)
        }

        log_data["opportunities"].append(log_entry)

        # Keep only recent opportunities
        log_data["opportunities"] = [
            opp for opp in log_data["opportunities"]
            if datetime.now(timezone.utc) - datetime.fromisoformat(opp["created_at"]) < timedelta(days=30)
        ]

        self.opportunity_log.write_text(json.dumps(log_data, indent=2))

        # Update conversion tracking
        self.conversion_data[task_id] = {
            "opportunity_id": opportunity.get("id", "unknown"),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "status": "pending",
            "impact_score": opportunity.get("impact_score", 0),
            "feasibility_score": opportunity.get("feasibility_score", 0)
        }
        self._save_conversion_data()

    def run(self, max_opportunities: int = 10) -> Dict[str, int]:
        """
        Run the opportunity integration process.

        Args:
            max_opportunities: Maximum number of opportunities to process

        Returns:
            Dict with processing statistics
        """
        if not OPPORTUNITY_FINDER_AVAILABLE or not self.opportunity_finder:
            logger.warning("Opportunity finder not available - skipping run")
            return {"total_opportunities": 0, "tasks_generated": 0, "skipped": 0}

        logger.info("Starting opportunity integration run")

        # Get last run time
        last_run = self._get_last_run_time()
        logger.info(f"Looking for opportunities since: {last_run}")

        # Find opportunities
        try:
            opportunities = self.opportunity_finder.find_all_opportunities(
                since=last_run,
                max_results=max_opportunities
            )
        except Exception as e:
            logger.error(f"Failed to find opportunities: {e}")
            return {"total_opportunities": 0, "tasks_generated": 0, "skipped": 0}

        logger.info(f"Found {len(opportunities)} opportunities")

        # Process opportunities
        tasks_generated = 0
        skipped = 0

        for opportunity in opportunities:
            # Generate opportunity ID
            opportunity_id = self._generate_opportunity_id(opportunity)
            opportunity["id"] = opportunity_id

            # Check for duplicates
            if self._is_duplicate_opportunity(opportunity_id):
                logger.info(f"Skipping duplicate opportunity: {opportunity_id}")
                skipped += 1
                continue

            # Generate task
            try:
                task_id = self._add_task_to_queue(opportunity)
                self._update_progress(task_id)
                self._log_opportunity(opportunity, task_id)

                logger.info(f"Generated task {task_id} from opportunity {opportunity_id}")
                tasks_generated += 1

            except Exception as e:
                logger.error(f"Failed to generate task from opportunity {opportunity_id}: {e}")

        # Update conversion tracking for completed tasks
        self._update_conversion_tracking()

        # Save last run time
        self._save_last_run_time()

        stats = {
            "total_opportunities": len(opportunities),
            "tasks_generated": tasks_generated,
            "skipped": skipped
        }

        logger.info(f"Opportunity integration complete: {stats}")
        return stats

    def _update_conversion_tracking(self) -> None:
        """Update conversion tracking based on completed tasks."""
        if not self.progress.exists():
            return

        progress_content = self.progress.read_text()

        # Check for completed tasks
        for task_id, conversion_info in self.conversion_data.items():
            if conversion_info["status"] == "pending":
                # Check if task is completed
                if f"{task_id}: COMPLETED" in progress_content:
                    created_at = datetime.fromisoformat(conversion_info["created_at"])
                    completed_at = datetime.now(timezone.utc)

                    resolution_time = (completed_at - created_at).total_seconds() / 3600  # hours

                    conversion_info["status"] = "completed"
                    conversion_info["completed_at"] = completed_at.isoformat()
                    conversion_info["resolution_time_hours"] = resolution_time

                    logger.info(f"Task {task_id} completed, resolution time: {resolution_time:.2f}h")

        self._save_conversion_data()

    def get_conversion_stats(self) -> Dict:
        """
        Get opportunity-to-task conversion statistics.

        Returns:
            OpportunityStats dict
        """
        total = len(self.conversion_data)
        completed = sum(1 for c in self.conversion_data.values() if c["status"] == "completed")
        pending = total - completed

        conversion_rate = (completed / total) if total > 0 else 0.0

        # Calculate average resolution time
        completed_tasks = [c for c in self.conversion_data.values() if c["status"] == "completed"]
        if completed_tasks:
            avg_resolution = sum(c["resolution_time_hours"] for c in completed_tasks) / len(completed_tasks)
        else:
            avg_resolution = 0.0

        return OpportunityStats(
            total_opportunities=total,
            tasks_generated=total,
            tasks_completed=completed,
            conversion_rate=conversion_rate,
            average_resolution_time_hours=avg_resolution,
            pending_tasks=pending
        ).to_dict()

    def get_recent_opportunities(self, hours: int = 24) -> List[Dict]:
        """
        Get recent opportunities from the log.

        Args:
            hours: Number of hours to look back

        Returns:
            List of recent opportunities
        """
        if not self.opportunity_log.exists():
            return []

        try:
            log_data = json.loads(self.opportunity_log.read_text())
            cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)

            recent = [
                opp for opp in log_data.get("opportunities", [])
                if datetime.fromisoformat(opp["created_at"]) >= cutoff
            ]

            return recent

        except Exception as e:
            logger.error(f"Failed to get recent opportunities: {e}")
            return []


def main():
    """CLI interface for Opportunity Integration."""
    import argparse

    parser = argparse.ArgumentParser(description="Opportunity Integration CLI")
    subparsers = parser.add_subparsers(dest='command', help='Available commands')

    # run command
    run_parser = subparsers.add_parser('run', help='Run opportunity integration')
    run_parser.add_argument('--max', type=int, default=10, help='Max opportunities to process')

    # stats command
    stats_parser = subparsers.add_parser('stats', help='Get conversion statistics')

    # recent command
    recent_parser = subparsers.add_parser('recent', help='Get recent opportunities')
    recent_parser.add_argument('--hours', type=int, default=24, help='Hours to look back')

    args = parser.parse_args()

    integration = OpportunityIntegration()

    if args.command == 'run':
        stats = integration.run(max_opportunities=args.max)
        print(f"Processed {stats['total_opportunities']} opportunities")
        print(f"Generated {stats['tasks_generated']} tasks")
        print(f"Skipped {stats['skipped']} duplicates")

    elif args.command == 'stats':
        stats = integration.get_conversion_stats()
        print(json.dumps(stats, indent=2))

    elif args.command == 'recent':
        recent = integration.get_recent_opportunities(hours=args.hours)
        print(f"Recent opportunities ({len(recent)}):")
        for opp in recent:
            print(f"  - {opp['id']}: {opp['title']} (task: {opp['task_id']})")

    else:
        parser.print_help()


if __name__ == "__main__":
    main()