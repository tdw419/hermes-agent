#!/usr/bin/env python3
"""
Eager Hermes Roadmap Executor
Automatically executes tasks from ROADMAP.md files using the Eager Hermes system.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional
import yaml


class RoadmapParser:
    """Parses ROADMAP.md files and extracts actionable tasks."""
    
    def __init__(self, roadmap_path: Path):
        self.roadmap_path = roadmap_path
        self.content = roadmap_path.read_text()
    
    def extract_tasks(self) -> List[Dict]:
        """Extract tasks from roadmap markdown."""
        tasks = []
        
        # Parse checklist items (- [ ] or - [x])
        current_phase = "General"
        
        for line in self.content.split('\n'):
            # Detect phase headers (## Phase X: Name)
            phase_match = re.match(r'^## (Phase \d+[:\s].+)', line)
            if phase_match:
                current_phase = phase_match.group(1).strip()
                continue
            
            # Detect checklist items
            task_match = re.match(r'^-\s+\[([ x])\]\s+(.+)', line)
            if task_match:
                status = "COMPLETED" if task_match.group(1) == 'x' else "PENDING"
                description = task_match.group(2).strip()
                
                # Extract priority from description if present
                priority = 5  # default priority
                if "(P1)" in description or "critical" in description.lower():
                    priority = 1
                elif "(P2)" in description or "high" in description.lower():
                    priority = 2
                elif "(P3)" in description or "medium" in description.lower():
                    priority = 3
                
                # Clean description
                clean_desc = re.sub(r'\s*\(P[0-9]\)', '', description).strip()
                
                task = {
                    "phase": current_phase,
                    "description": clean_desc,
                    "status": status,
                    "priority": priority,
                    "source": str(self.roadmap_path)
                }
                tasks.append(task)
        
        return tasks
    
    def get_pending_tasks(self) -> List[Dict]:
        """Get only pending tasks sorted by priority."""
        all_tasks = self.extract_tasks()
        pending = [t for t in all_tasks if t["status"] == "PENDING"]
        return sorted(pending, key=lambda x: x["priority"])
    
    def mark_task_complete(self, task_description: str) -> bool:
        """Mark a task as complete in the roadmap file."""
        escaped_desc = re.escape(task_description)
        pattern = f'-\\s+\\[\\]\\s+{escaped_desc}'
        replacement = f'- [x] {task_description}'
        
        new_content = re.sub(pattern, replacement, self.content)
        
        if new_content != self.content:
            self.roadmap_path.write_text(new_content)
            return True
        return False


class RoadmapExecutor:
    """Executes roadmap tasks using Eager Hermes components."""
    
    def __init__(self, project_path: Optional[Path] = None):
        self.project_path = project_path or Path.cwd()
        self.eager_dir = self.project_path / "eager_ai"
        
        # Check if eager-hermes is available
        if not self.eager_dir.exists():
            print(f"Warning: Eager Hermes not found at {self.eager_dir}")
            print("Using eager-hermes from current directory...")
            self.eager_dir = self.project_path
    
    def load_roadmap_tasks(self, roadmap_path: Path) -> List[Dict]:
        """Load and parse roadmap tasks."""
        parser = RoadmapParser(roadmap_path)
        return parser.get_pending_tasks()
    
    def convert_to_eager_task(self, roadmap_task: Dict) -> Dict:
        """Convert a roadmap task to Eager Hermes format."""
        # Generate task ID from description
        task_id = "TASK_" + "".join(c for c in roadmap_task["description"][:10].upper() if c.isalnum())
        
        # Infer task type from description
        desc_lower = roadmap_task["description"].lower()
        if any(word in desc_lower for word in ["test", "verify", "check"]):
            task_type = "testing"
        elif any(word in desc_lower for word in ["document", "readme", "guide"]):
            task_type = "documentation"
        elif any(word in desc_lower for word in ["deploy", "release", "publish"]):
            task_type = "deployment"
        else:
            task_type = "implementation"
        
        return {
            "id": task_id,
            "priority": roadmap_task["priority"],
            "type": task_type,
            "description": f"[{roadmap_task['phase']}] {roadmap_task['description']}",
            "dependencies": [],
            "receipt_criteria": f"Task '{roadmap_task['description']}' completed successfully",
            "test_command": "# TODO: Add specific test command",
            "context": {
                "phase": roadmap_task["phase"],
                "source": roadmap_task["source"]
            }
        }
    
    def execute_roadmap(
        self,
        roadmap_path: Path,
        max_tasks: int = 3,
        interactive: bool = False
    ) -> List[Dict]:
        """
        Execute pending tasks from a roadmap.
        
        Args:
            roadmap_path: Path to ROADMAP.md file
            max_tasks: Maximum number of tasks to execute
            interactive: If True, ask for confirmation before each task
        
        Returns:
            List of execution results
        """
        print(f"Loading roadmap: {roadmap_path}")
        
        # Load pending tasks
        pending_tasks = self.load_roadmap_tasks(roadmap_path)
        if not pending_tasks:
            print("No pending tasks found in roadmap.")
            return []
        
        print(f"Found {len(pending_tasks)} pending tasks")
        
        # Execute tasks
        results = []
        for i, task in enumerate(pending_tasks[:max_tasks], 1):
            print(f"\n{'='*60}")
            print(f"Task {i}/{min(max_tasks, len(pending_tasks))}")
            print(f"Phase: {task['phase']}")
            print(f"Description: {task['description']}")
            print(f"Priority: {task['priority']}")
            
            if interactive:
                response = input("Execute this task? [y/n/q] ")
                if response.lower() == 'q':
                    break
                elif response.lower() != 'y':
                    continue
            
            # Convert to Eager task
            eager_task = self.convert_to_eager_task(task)
            
            # Add to Eager queue
            try:
                add_result = subprocess.run(
                    [
                        "python3",
                        str(self.eager_dir / "eager_queue.py"),
                        "add",
                        "--priority", str(eager_task["priority"]),
                        "--type", eager_task["type"],
                        "--description", eager_task["description"],
                        "--receipt", eager_task["receipt_criteria"],
                        "--test", eager_task["test_command"]
                    ],
                    capture_output=True,
                    text=True,
                    cwd=str(self.eager_dir)
                )
                
                if add_result.returncode == 0:
                    # Extract task ID from output
                    task_id_match = re.search(r'(TASK_\d+)', add_result.stdout)
                    task_id = task_id_match.group(1) if task_id_match else "UNKNOWN"
                    
                    print(f"✓ Task added to queue: {task_id}")
                    
                    results.append({
                        "task_id": task_id,
                        "description": task["description"],
                        "status": "queued",
                        "output": add_result.stdout
                    })
                else:
                    print(f"✗ Failed to add task: {add_result.stderr}")
                    results.append({
                        "task_id": "FAILED",
                        "description": task["description"],
                        "status": "failed",
                        "error": add_result.stderr
                    })
            
            except Exception as e:
                print(f"✗ Error processing task: {e}")
                results.append({
                    "task_id": "ERROR",
                    "description": task["description"],
                    "status": "error",
                    "error": str(e)
                })
        
        return results
    
    def get_progress_summary(self, roadmap_path: Path) -> Dict:
        """Get progress summary for a roadmap."""
        parser = RoadmapParser(roadmap_path)
        all_tasks = parser.extract_tasks()
        
        completed = len([t for t in all_tasks if t["status"] == "COMPLETED"])
        pending = len([t for t in all_tasks if t["status"] == "PENDING"])
        
        # Group by phase
        by_phase = {}
        for task in all_tasks:
            phase = task["phase"]
            if phase not in by_phase:
                by_phase[phase] = {"completed": 0, "pending": 0}
            
            if task["status"] == "COMPLETED":
                by_phase[phase]["completed"] += 1
            else:
                by_phase[phase]["pending"] += 1
        
        return {
            "total_tasks": len(all_tasks),
            "completed": completed,
            "pending": pending,
            "completion_rate": completed / len(all_tasks) if all_tasks else 0,
            "by_phase": by_phase
        }


def main():
    parser = argparse.ArgumentParser(
        description="Execute roadmap tasks using Eager Hermes"
    )
    parser.add_argument(
        'roadmap',
        type=Path,
        help='Path to ROADMAP.md file'
    )
    parser.add_argument(
        '--max-tasks',
        type=int,
        default=3,
        help='Maximum number of tasks to execute (default: 3)'
    )
    parser.add_argument(
        '--interactive',
        action='store_true',
        help='Ask for confirmation before each task'
    )
    parser.add_argument(
        '--summary-only',
        action='store_true',
        help='Only show progress summary, don\'t execute tasks'
    )
    parser.add_argument(
        '--eager-dir',
        type=Path,
        default=None,
        help='Path to Eager Hermes directory (default: ./eager_ai)'
    )
    
    args = parser.parse_args()
    
    # Check if roadmap exists
    if not args.roadmap.exists():
        print(f"Error: Roadmap not found: {args.roadmap}")
        sys.exit(1)
    
    # Initialize executor
    executor = RoadmapExecutor(args.eager_dir)
    
    if args.summary_only:
        # Show progress summary only
        summary = executor.get_progress_summary(args.roadmap)
        print(f"\nRoadmap Progress: {args.roadmap.name}")
        print(f"{'='*60}")
        print(f"Total Tasks: {summary['total_tasks']}")
        print(f"Completed: {summary['completed']} ({summary['completion_rate']:.1%})")
        print(f"Pending: {summary['pending']}")
        
        print(f"\nPhase Breakdown:")
        for phase, counts in summary['by_phase'].items():
            total = counts['completed'] + counts['pending']
            rate = counts['completed'] / total if total > 0 else 0
            print(f"  {phase}: {counts['completed']}/{total} ({rate:.1%})")
        
        print(f"\nNext Priority Tasks:")
        pending = executor.load_roadmap_tasks(args.roadmap)
        for task in pending[:5]:
            print(f"  - [{task['priority']}] {task['description']}")
    
    else:
        # Execute tasks
        results = executor.execute_roadmap(
            args.roadmap,
            max_tasks=args.max_tasks,
            interactive=args.interactive
        )
        
        print(f"\n{'='*60}")
        print(f"Execution Summary:")
        queued = len([r for r in results if r["status"] == "queued"])
        failed = len([r for r in results if r["status"] in ["failed", "error"]])
        print(f"Tasks queued: {queued}")
        print(f"Tasks failed: {failed}")
        
        if results:
            print(f"\nNext steps:")
            print(f"1. Monitor queue: python3 {executor.eager_dir}/eager_queue.py list")
            print(f"2. Check status: python3 {executor.eager_dir}/eager_state.py get-task <task_id>")
            print(f"3. View progress: python3 {args.eager_dir}/roadmap_executor.py {args.roadmap} --summary-only")


if __name__ == "__main__":
    main()