#!/usr/bin/env python3
"""
Eager Task Queue Management
Add, remove, list tasks for Ralph Loop execution
"""

import os
import re
import sys
import argparse
from datetime import datetime
from pathlib import Path

STATE_DIR = Path.home() / ".hermes" / "eager-state"
TASK_QUEUE = STATE_DIR / "task_queue.md"
PROGRESS = STATE_DIR / "progress.txt"


def atomic_write(path, content):
    """Write content atomically using temp file + rename"""
    import tempfile
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    
    with tempfile.NamedTemporaryFile(
        mode='w',
        dir=path.parent,
        prefix=path.name,
        delete=False
    ) as f:
        f.write(content)
        temp_path = f.name
    
    os.rename(temp_path, path)


def read_task_queue():
    """Parse task_queue.md into structured data"""
    if not TASK_QUEUE.exists():
        return {"pending": {}, "in_progress": {}, "completed": {}}
    
    content = TASK_QUEUE.read_text()
    tasks = {"pending": {}, "in_progress": {}, "completed": {}}
    
    # Simple markdown parsing - look for task headers
    current_section = None
    for line in content.split('\n'):
        if line.startswith('## Pending Tasks'):
            current_section = "pending"
        elif line.startswith('## In Progress Tasks'):
            current_section = "in_progress"
        elif line.startswith('## Completed Tasks'):
            current_section = "completed"
        elif line.startswith('### TASK_'):
            task_id = line.split()[1]
            if current_section:
                tasks[current_section][task_id] = {"raw": line}
    
    return tasks


def read_progress():
    """Parse progress.txt into task status"""
    if not PROGRESS.exists():
        return {}
    
    progress = {}
    for line in PROGRESS.read_text().split('\n'):
        if line.startswith('TASK_'):
            parts = line.split(':', 1)
            task_id = parts[0]
            status_info = parts[1].strip()
            progress[task_id] = status_info
    
    return progress


def generate_task_id(progress):
    """Generate next task ID"""
    existing_ids = []
    for task_id in progress.keys():
        match = re.search(r'TASK_(\d+)', task_id)
        if match:
            existing_ids.append(int(match.group(1)))
    
    if not existing_ids:
        return "TASK_001"
    
    next_num = max(existing_ids) + 1
    return f"TASK_{next_num:03d}"


def add_task(args):
    """Add a new task to the queue"""
    task_id = args.task_id or generate_task_id(read_progress())
    priority = args.priority or 5
    task_type = args.type or "code_generation"
    description = args.description or input("Task description: ")
    dependencies = args.depends or []
    receipt_criteria = args.receipt or input("Receipt criteria: ")
    test_command = args.test or ""
    
    # Update task_queue.md
    queue_content = TASK_QUEUE.read_text() if TASK_QUEUE.exists() else ""
    
    # Find "## Pending Tasks" section and append
    task_entry = f"""
### {task_id}
- **Priority**: {priority}
- **Type**: {task_type}
- **Description**: {description}
- **Dependencies**: {', '.join(dependencies) if dependencies else 'None'}
- **Receipt Criteria**: {receipt_criteria}
- **Test Command**: `{test_command}`
- **Created**: {datetime.utcnow().isoformat()}Z
"""
    
    if "## Pending Tasks" in queue_content:
        queue_content = queue_content.replace("## Pending Tasks", f"## Pending Tasks\n{task_entry}")
    else:
        queue_content += f"\n## Pending Tasks\n{task_entry}"
    
    atomic_write(TASK_QUEUE, queue_content)
    
    # Update progress.txt
    progress_content = PROGRESS.read_text() if PROGRESS.exists() else ""
    deps_str = f"depends_on=[{','.join(dependencies)}]" if dependencies else ""
    new_line = f"\n{task_id}: PENDING priority={priority} {deps_str}"
    
    if "# Current State" in progress_content:
        progress_content = progress_content.replace("# Current State", f"# Current State{new_line}")
    else:
        progress_content = f"# Current State{new_line}"
    
    atomic_write(PROGRESS, progress_content)
    
    print(f"✓ Added task {task_id}")
    print(f"  Priority: {priority}")
    print(f"  Type: {task_type}")
    print(f"  Description: {description}")


def list_tasks(args):
    """List all tasks in the queue"""
    progress = read_progress()
    
    print("\n=== Task Queue ===\n")
    
    for status in ["PENDING", "IN_PROGRESS", "UNDER_REVIEW", "COMPLETED", "FAILED", "BLOCKED"]:
        matching = [tid for tid, info in progress.items() if status in info]
        if matching:
            print(f"## {status.replace('_', ' ')} ({len(matching)})")
            for task_id in sorted(matching):
                info = progress[task_id]
                print(f"  - {task_id}: {info}")
            print()
    
    if not progress:
        print("No tasks in queue")


def remove_task(args):
    """Remove a task from the queue"""
    task_id = args.task_id
    
    # Update progress.txt
    progress_content = PROGRESS.read_text()
    lines = [line for line in progress_content.split('\n') if not line.startswith(f'{task_id}:')]
    atomic_write(PROGRESS, '\n'.join(lines))
    
    # Update task_queue.md (remove the task section)
    queue_content = TASK_QUEUE.read_text()
    lines = queue_content.split('\n')
    new_lines = []
    skip = False
    for line in lines:
        if line.startswith(f'### {task_id}'):
            skip = True
        elif skip and line.startswith('### '):
            skip = False
        elif not skip:
            new_lines.append(line)
    
    atomic_write(TASK_QUEUE, '\n'.join(new_lines))
    
    print(f"✓ Removed task {task_id}")


def update_task(args):
    """Update task status manually"""
    task_id = args.task_id
    new_status = args.status.upper()
    timestamp = datetime.utcnow().isoformat() + "Z"
    
    progress_content = PROGRESS.read_text()
    lines = progress_content.split('\n')
    
    for i, line in enumerate(lines):
        if line.startswith(f'{task_id}:'):
            if new_status == "COMPLETED":
                receipt_id = f"receipt://{task_id}"
                lines[i] = f"{task_id}: COMPLETED {timestamp} {receipt_id}"
            else:
                lines[i] = f"{task_id}: {new_status} started={timestamp}"
            break
    
    atomic_write(PROGRESS, '\n'.join(lines))
    print(f"✓ Updated {task_id} to {new_status}")


def main():
    parser = argparse.ArgumentParser(description="Eager Task Queue Management")
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    # Add command
    add_parser = subparsers.add_parser('add', help='Add a new task')
    add_parser.add_argument('--task-id', help='Task ID (auto-generated if not specified)')
    add_parser.add_argument('--priority', type=int, help='Priority 1-10 (default: 5)')
    add_parser.add_argument('--type', help='Task type: planning, code_generation, bug_fix, test_writing, refactoring, architecture, code_review')
    add_parser.add_argument('--description', help='Task description')
    add_parser.add_argument('--depends', nargs='*', help='Dependency task IDs')
    add_parser.add_argument('--receipt', help='Receipt criteria')
    add_parser.add_argument('--test', help='Test command for verification')
    add_parser.set_defaults(func=add_task)
    
    # List command
    list_parser = subparsers.add_parser('list', help='List all tasks')
    list_parser.set_defaults(func=list_tasks)
    
    # Remove command
    remove_parser = subparsers.add_parser('remove', help='Remove a task')
    remove_parser.add_argument('task_id', help='Task ID to remove')
    remove_parser.set_defaults(func=remove_task)
    
    # Update command
    update_parser = subparsers.add_parser('update', help='Update task status')
    update_parser.add_argument('task_id', help='Task ID')
    update_parser.add_argument('status', help='New status: PENDING, IN_PROGRESS, UNDER_REVIEW, COMPLETED, FAILED, BLOCKED')
    update_parser.set_defaults(func=update_task)
    
    args = parser.parse_args()
    
    if args.command:
        args.func(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()