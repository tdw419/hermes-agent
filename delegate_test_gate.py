#!/usr/bin/env python3
"""
Test-Gated Delegation Wrapper
Wrap delegate_task with automatic test execution and auto-fix loops.
"""

import logging
from typing import Dict, Optional
from datetime import datetime

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(message)s'
)
logger = logging.getLogger("test_gate")


def delegate_with_test_gate(
    task_description: str,
    test_command: str,
    max_attempts: int = 3,
    workdir: str = "."
) -> Dict:
    """
    Execute task with test-gated verification.
    
    Args:
        task_description: What to implement
        test_command: Command to verify success
        max_attempts: Maximum fix attempts (default: 3)
        workdir: Working directory for tests (default: ".")
    
    Returns:
        Result dict with status, attempts, and test output
    
    Raises:
        RuntimeError: If all attempts fail
    """
    logger.info(f"Test-gated delegation: {task_description[:50]}...")
    
    from hermes_tools import delegate_task, terminal
    
    for attempt in range(max_attempts):
        logger.info(f"Attempt {attempt + 1}/{max_attempts}")
        
        # Delegate task execution
        result = delegate_task(goal=task_description)
        logger.info(f"Delegation completed")
        
        # Run test command
        logger.info(f"Running test: {test_command}")
        test_result = terminal(test_command, workdir=workdir)
        
        if test_result.exit_code == 0:
            logger.info(f"✓ Tests passed on attempt {attempt + 1}")
            return {
                'status': 'success',
                'attempts': attempt + 1,
                'test_output': test_result.output,
                'delegation_result': result
            }
        
        # Test failed - spawn fix subagent
        logger.warning(f"✗ Tests failed on attempt {attempt + 1}")
        logger.warning(f"Test output: {test_result.output[:200]}")
        
        if attempt < max_attempts - 1:
            fix_prompt = f"""
Task: {task_description}

Test failed with exit code {test_result.exit_code}:

{test_result.output}

{test_result.error if test_result.error else ''}

Fix the issue and verify the fix passes tests.
Do NOT ask for permission - execute autonomously.
"""
            logger.info("Spawning fix subagent...")
            delegate_task(goal=fix_prompt)
    
    # All attempts failed
    error_msg = f"Failed after {max_attempts} attempts"
    logger.error(error_msg)
    raise RuntimeError(error_msg)


def write_test_gate_receipt(
    task_id: str,
    task_description: str,
    result: Dict,
    receipts_dir: str = "~/.hermes/eager-state/receipts"
) -> None:
    """
    Write receipt capturing all test-gated attempts.
    
    Args:
        task_id: Task identifier
        task_description: What was attempted
        result: Result from delegate_with_test_gate
        receipts_dir: Directory to write receipts
    """
    import os
    from pathlib import Path
    
    receipts_path = Path(receipts_dir).expanduser()
    receipts_path.mkdir(parents=True, exist_ok=True)
    
    receipt_file = receipts_path / f"{task_id}_test_gate_receipt.md"
    timestamp = datetime.utcnow().isoformat() + "Z"
    
    receipt_content = f"""# Test-Gated Receipt: {task_id}

**Timestamp**: {timestamp}
**Status**: {result.get('status', 'UNKNOWN')}
**Attempts**: {result.get('attempts', 0)}

## Task Description

{task_description}

## Final Test Output

```
{result.get('test_output', 'No test output')}
```

## Delegation Result

{result.get('delegation_result', 'No delegation result')}
"""
    
    receipt_file.write_text(receipt_content)
    logger.info(f"Wrote test-gated receipt: {receipt_file}")


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Test-gated delegation wrapper")
    parser.add_argument('task', help='Task description')
    parser.add_argument('test', help='Test command')
    parser.add_argument('--max-attempts', type=int, default=3, help='Max attempts (default: 3)')
    parser.add_argument('--workdir', default='.', help='Working directory')
    
    args = parser.parse_args()
    
    try:
        result = delegate_with_test_gate(
            task_description=args.task,
            test_command=args.test,
            max_attempts=args.max_attempts,
            workdir=args.workdir
        )
        print(f"\n✓ Success after {result['attempts']} attempts")
    except RuntimeError as e:
        print(f"\n✗ {e}")
        exit(1)