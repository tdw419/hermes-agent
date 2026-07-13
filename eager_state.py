#!/usr/bin/env python3
"""
Eager State Manager - CLI for Ralph Loop state operations.
Provides atomic reads/writes for task queue, progress, and receipts.
"""

import argparse
import json
import re
import sys
import tempfile
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Dict, List

# Configuration
STATE_DIR = Path.home() / ".hermes" / "eager-state"
TASK_QUEUE = STATE_DIR / "task_queue.md"
PROGRESS = STATE_DIR / "progress.txt"


def atomic_write(path: Path, content: str) -> None:
    """Write content atomically using temp file + rename"""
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


def parse_progress() -> Dict[str, Dict]:
    """Parse progress.txt into structured data"""
    if not PROGRESS.exists():
        return {}
    
    content = PROGRESS.read_text()
    tasks: Dict[str, Dict] = {}
    
    for line in content.split('\n'):
        line = line.strip()
        if not line or line.startswith('#') or not line.startswith('TASK_'):
            continue
        
        match = re.match(r'(TASK_\d+):\s*(\w+)\s*(.*)', line)
        if match:
            task_id, status, metadata = match.groups()
            tasks[task_id] = {
                'status': status,
                'metadata': metadata.strip()
            }
    
    return tasks


def parse_task_queue() -> Dict[str, Dict]:
    """Parse task_queue.md into structured data"""
    if not TASK_QUEUE.exists():
        return {}
    
    content = TASK_QUEUE.read_text()
    tasks: Dict[str, Dict] = {}
    
    current_task_id: Optional[str] = None
    current_task: Dict = {}
    
    for line in content.split('\n'):
        if line.startswith('### TASK_'):
            if current_task_id:
                tasks[current_task_id] = current_task
            current_task_id = line.split()[1]
            current_task = {'id': current_task_id}
        
        elif current_task_id and line.startswith('- **'):
            if '- **Priority**:' in line:
                current_task['priority'] = int(line.split(':')[1].strip())  # type: ignore
            elif '- **Type**:' in line:
                current_task['type'] = line.split(':')[1].strip()
            elif '- **Description**:' in line:
                current_task['description'] = line.split(':', 1)[1].strip()
            elif '- **Dependencies**:' in line:
                deps_str = line.split(':')[1].strip()
                current_task['dependencies'] = [d.strip() for d in deps_str.split(',') if d.strip() and d != 'None']  # type: ignore
            elif '- **Receipt Criteria**:' in line:
                current_task['receipt_criteria'] = line.split(':', 1)[1].strip()
            elif '- **Test Command**:' in line:
                current_task['test_command'] = line.split(':', 1)[1].strip().strip('`')
            elif '- **Created**:' in line:
                current_task['created'] = line.split(':')[1].strip()
    
    if current_task_id:
        tasks[current_task_id] = current_task
    
    return tasks


def get_next_pending_task() -> Optional[str]:
    """Find highest-priority pending task with satisfied dependencies"""
    progress = parse_progress()
    queue = parse_task_queue()
    
    pending_tasks: List = []
    
    for task_id, task_info in queue.items():
        if task_id not in progress:
            continue
        
        if progress[task_id]['status'] != 'PENDING':
            continue
        
        deps: List = task_info.get('dependencies', [])  # type: ignore
        all_deps_met = all(
            progress.get(dep, {}).get('status') == 'COMPLETED'
            for dep in deps
        )
        
        if not all_deps_met:
            continue
        
        pending_tasks.append((task_id, task_info))
    
    if not pending_tasks:
        return None
    
    pending_tasks.sort(key=lambda x: x[1].get('priority', 999))
    return pending_tasks[0][0]


def update_status(task_id: str, status: str) -> None:
    """Update task status atomically"""
    content = PROGRESS.read_text() if PROGRESS.exists() else ""
    lines = content.split('\n')
    updated_lines = []
    
    timestamp = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
    
    for line in lines:
        if line.startswith(f'{task_id}:'):
            if status == 'COMPLETED':
                receipt_id = f"receipt://{task_id}"
                updated_lines.append(f"{task_id}: COMPLETED {timestamp} {receipt_id}")
            elif status == 'FAILED':
                updated_lines.append(f"{task_id}: FAILED {timestamp}")
            elif status == 'IN_PROGRESS':
                updated_lines.append(f"{task_id}: IN_PROGRESS started={timestamp}")
            else:
                updated_lines.append(f"{task_id}: {status} {timestamp}")
        else:
            updated_lines.append(line)
    
    atomic_write(PROGRESS, '\n'.join(updated_lines))


def get_task_details(task_id: str) -> Dict:
    """Get task details from queue"""
    queue = parse_task_queue()
    return queue.get(task_id, {})


def write_receipt(task_id: str, task_info: Dict, status: str, output: str = "") -> str:
    """Write receipt and return path"""
    receipts_dir = STATE_DIR / "receipts"
    receipts_dir.mkdir(parents=True, exist_ok=True)
    
    receipt_path = receipts_dir / f"{task_id}_receipt.md"
    timestamp = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
    
    receipt_content = f"""# Receipt: {task_id}

**Task ID**: {task_id}
**Timestamp**: {timestamp}
**Status**: {status}

## Task Details

- **Priority**: {task_info.get('priority', 'N/A')}
- **Type**: {task_info.get('type', 'N/A')}
- **Description**: {task_info.get('description', 'N/A')}

## Execution Output

{output}
"""
    
    receipt_path.write_text(receipt_content)
    return str(receipt_path)


def main():
    parser = argparse.ArgumentParser(description="Eager State Manager CLI")
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    # next-task command
    next_parser = subparsers.add_parser('next-task', help='Get next pending task')
    next_parser.set_defaults(func=lambda args: print(get_next_pending_task() or ""))
    
    # get-task command
    get_parser = subparsers.add_parser('get-task', help='Get task details')
    get_parser.add_argument('task_id', help='Task ID')
    get_parser.set_defaults(func=lambda args: print(json.dumps(get_task_details(args.task_id))))
    
    # update-status command
    update_parser = subparsers.add_parser('update-status', help='Update task status')
    update_parser.add_argument('task_id', help='Task ID')
    update_parser.add_argument('status', help='New status')
    update_parser.set_defaults(func=lambda args: (update_status(args.task_id, args.status), None)[1])
    
    # write-receipt command
    receipt_parser = subparsers.add_parser('write-receipt', help='Write receipt')
    receipt_parser.add_argument('task_id', help='Task ID')
    receipt_parser.add_argument('status', help='Task status')
    receipt_parser.add_argument('--output', default='', help='Execution output')
    receipt_parser.set_defaults(func=lambda args: print(write_receipt(args.task_id, get_task_details(args.task_id), args.status, args.output)))
    
    args = parser.parse_args()
    
    if args.command:
        result = args.func(args)
        if result is not None:
            print(result)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()

def compact_context(session_context: str, threshold: float = 0.5) -> Dict:
    """
    Compacts session context by extracting key state information.
    
    Args:
        session_context: Full session context string
        threshold: Token utilization threshold (0.0-1.0)
    
    Returns:
        Dict with compacted state summary
    """
    timestamp = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
    
    # Extract key state from session context
    state_summary = {
        "timestamp": timestamp,
        "threshold": threshold,
        "completed_actions": [],
        "current_task": None,
        "pending_decisions": [],
        "learned_patterns": []
    }
    
    # Parse session context for key information
    lines = session_context.split('\n')
    for line in lines:
        line = line.strip()
        
        # Detect completed actions (look for ✓ or "completed" markers)
        if '✓' in line or 'completed' in line.lower():
            state_summary["completed_actions"].append(line[:100])  # Truncate long lines
        
        # Detect current task
        if line.startswith('Task:') or line.startswith('Current task:'):
            state_summary["current_task"] = line.split(':', 1)[1].strip() if ':' in line else line
        
        # Detect pending decisions
        if '?' in line and ('TODO' in line or 'PENDING' in line):
            state_summary["pending_decisions"].append(line[:100])
    
    # Write to checkpoint.md
    checkpoint_path = STATE_DIR / "checkpoint.md"
    checkpoint_content = f"""# Context Compaction Checkpoint

**Timestamp**: {timestamp}
**Utilization Threshold**: {threshold}

## Current Task

{state_summary.get('current_task', 'No current task')}

## Completed Actions

{chr(10).join(f'- {action}' for action in state_summary['completed_actions'][:10])}

## Pending Decisions

{chr(10).join(f'- {decision}' for decision in state_summary['pending_decisions'][:5])}

## Next Steps

Continue from this checkpoint with preserved state.
"""
    
    atomic_write(checkpoint_path, checkpoint_content)
    
    return state_summary
