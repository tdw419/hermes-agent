#!/usr/bin/env python3
"""
Eager Manual Approval - Force-approve tasks bypassing reviewer.
Use for emergencies or when reviewer is too strict.
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

STATE_DIR = Path.home() / ".hermes" / "eager-state"
PROGRESS = STATE_DIR / "progress.txt"
TASK_QUEUE = STATE_DIR / "task_queue.md"
RECEIPTS_DIR = STATE_DIR / "receipts"


def atomic_write(path: Path, content: str) -> None:
    """Write content atomically using temp file + rename"""
    import tempfile
    import os
    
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


def approve_task(task_id: str, reason: str = "MANUAL_APPROVAL") -> str:
    """
    Force-approve a task bypassing reviewer.
    
    Args:
        task_id: Task ID to approve (e.g., TASK_001)
        reason: Approval reason (defaults to MANUAL_APPROVAL)
    
    Returns:
        Receipt path
    """
    timestamp = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
    receipt_id = f"receipt://{task_id}"
    
    # Update progress.txt
    if PROGRESS.exists():
        content = PROGRESS.read_text()
        lines = content.split('\n')
        updated_lines = []
        
        for line in lines:
            if line.startswith(f'{task_id}:'):
                updated_lines.append(f"{task_id}: COMPLETED {timestamp} {receipt_id} manual={reason}")
            else:
                updated_lines.append(line)
        
        atomic_write(PROGRESS, '\n'.join(updated_lines))
    else:
        atomic_write(PROGRESS, f"{task_id}: COMPLETED {timestamp} {receipt_id} manual={reason}\n")
    
    # Write manual approval receipt
    RECEIPTS_DIR.mkdir(parents=True, exist_ok=True)
    receipt_path = RECEIPTS_DIR / f"{task_id}_manual_approval.md"
    
    receipt_content = f"""# Manual Approval Receipt: {task_id}

**Task ID**: {task_id}
**Timestamp**: {timestamp}
**Approval Type**: MANUAL_OVERRIDE
**Reason**: {reason}

## Details

This task was force-approved by human operator, bypassing the normal reviewer workflow.
The reviewer check was skipped due to: {reason}

## Verification

Human operator verified task completion manually.
No automated test results available.
"""
    
    receipt_path.write_text(receipt_content)
    
    return str(receipt_path)


def main():
    parser = argparse.ArgumentParser(
        description="Eager Manual Approval - Force-approve tasks bypassing reviewer"
    )
    parser.add_argument('task_id', help='Task ID to approve (e.g., TASK_001)')
    parser.add_argument(
        '--reason',
        default='MANUAL_APPROVAL',
        help='Approval reason (default: MANUAL_APPROVAL)'
    )
    
    args = parser.parse_args()
    
    # Validate task ID format
    if not args.task_id.startswith('TASK_'):
        print(f"Error: Invalid task ID format '{args.task_id}'. Expected TASK_XXX format")
        sys.exit(1)
    
    # Approve task
    try:
        receipt_path = approve_task(args.task_id, args.reason)
        print(f"✓ Approved {args.task_id}")
        print(f"  Reason: {args.reason}")
        print(f"  Receipt: {receipt_path}")
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()