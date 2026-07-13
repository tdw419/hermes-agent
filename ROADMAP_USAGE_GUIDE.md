# Using Eager Hermes to Execute Roadmaps

## Quick Start

Eager Hermes can automatically execute tasks from any ROADMAP.md file. Here's how:

## 1. Roadmap Format

Your ROADMAP.md should use checklist format:

```markdown
# Project Roadmap

## Phase 1: Foundation
- [x] Set up project structure
- [ ] Implement core features
- [ ] Add unit tests (P1)
- [ ] Write documentation

## Phase 2: Advanced Features
- [ ] Implement API integration
- [ ] Add authentication (P2)
- [ ] Performance optimization
- [ ] Deploy to production (critical)
```

## 2. Execute Roadmap Tasks

### Interactive Mode (Recommended for Testing)

```bash
cd /home/jericho/projects/zion/projects/eagar_ai

# Execute up to 3 tasks with confirmation prompts
python3 roadmap_executor.py /path/to/your/ROADMAP.md --interactive --max-tasks 3
```

### Automated Mode (Production)

```bash
# Execute top 5 pending tasks automatically
python3 roadmap_executor.py /path/to/your/ROADMAP.md --max-tasks 5
```

### Progress Summary Only

```bash
# See current progress without executing tasks
python3 roadmap_executor.py /path/to/your/ROADMAP.md --summary-only
```

## 3. Examples

### Example 1: Geometry OS Roadmap

```bash
# Check progress on Geometry OS
python3 roadmap_executor.py ~/projects/geometry_os/ROADMAP.md --summary-only

# Execute next priority task
python3 roadmap_executor.py ~/projects/geometry_os/ROADMAP.md --interactive --max-tasks 1
```

### Example 2: Current Project Roadmap

```bash
# Execute tasks in current project
python3 roadmap_executor.py ./ROADMAP.md --max-tasks 2

# Check what's pending
python3 roadmap_executor.py ./ROADMAP.md --summary-only
```

### Example 3: Multi-Project Management

```bash
# Create a script to execute roadmaps across multiple projects
for project in geometry_os webgpu-llm eager-hermes; do
  echo "Processing $project..."
  python3 roadmap_executor.py ~/projects/$project/ROADMAP.md --max-tasks 2
done
```

## 4. How It Works

1. **Parse Roadmap**: Extracts tasks from checklist items (`- [ ]` or `- [x]`)
2. **Prioritize**: Automatically assigns priorities based on keywords:
   - "critical" → Priority 1
   - "P1" or "high" → Priority 2  
   - "P2" or "medium" → Priority 3
   - Default → Priority 5
3. **Queue Tasks**: Converts roadmap tasks to Eager Hermes format
4. **Execute**: Runs autonomous Ralph Loop to complete tasks
5. **Track Progress**: Updates status and generates receipts

## 5. Advanced Usage

### Custom Task Types

The executor automatically infers task types from descriptions:
- "test", "verify", "check" → testing
- "document", "readme", "guide" → documentation  
- "deploy", "release", "publish" → deployment
- Everything else → implementation

### Specifying Test Commands

For automatic verification, edit your roadmap to include test commands:

```markdown
- [ ] Implement authentication
  Test command: pytest tests/test_auth.py -v
```

### Integration with Cron

Schedule automatic roadmap execution:

```bash
# Add to cron (runs every 30 minutes)
*/30 * * * * cd /home/jericho/projects/zion/projects/eagar_ai && python3 roadmap_executor.py ~/projects/geometry_os/ROADMAP.md --max-tasks 1 >> ~/cron/roadmap.log 2>&1
```

## 6. Real Workflow Example

### Scenario: You're working on Geometry OS

```bash
# 1. Start day - check what's pending
cd ~/projects/geometry_os
python3 ~/projects/zion/projects/eagar_ai/roadmap_executor.py ROADMAP.md --summary-only

# Output shows:
# Total Tasks: 45
# Completed: 32 (71.1%)
# Pending: 13
# Next Priority Tasks:
#   - [1] Implement GPU memory manager
#   - [2] Fix interrupt handling
#   - [2] Add cache invalidation

# 2. Execute top priority task
python3 ~/projects/zion/projects/eagar_ai/roadmap_executor.py ROADMAP.md --max-tasks 1

# Output:
# Task 1/1
# Phase: Phase 5: Memory Management  
# Description: Implement GPU memory manager
# Priority: 1
# ✓ Task added to queue: TASK_GPU_MEMORY_001

# 3. Monitor execution
cd ~/projects/zion/projects/eagar_ai
python3 eager_queue.py list

# 4. Check specific task status
python3 eager_state.py get-task TASK_GPU_MEMORY_001

# 5. View system progress
python3 eager_state.py get-progress
```

## 7. Integration with Your Existing Workflow

### With Obsidian

The roadmap executor integrates seamlessly with `obsidian_sync.py`:

```bash
# After executing tasks, sync to your Obsidian vault
python3 obsidian_sync.py --status-only

# This updates your Hermes Agent Status.md with task progress
```

### With Worker-Reviewer Loop

For high-quality code:

```bash
# The Ralph Loop automatically picks up queued tasks
# The Worker-Reviewer loop verifies each completion

# Just queue the tasks and let the autonomous system handle it
python3 roadmap_executor.py ROADMAP.md --max-tasks 5
```

### With Docker Sandbox

For safe execution:

```bash
# Tasks execute in isolated containers automatically
# No need to manually specify - the system handles safety
```

## 8. Multi-Roadmap Management

Create a master roadmap that includes sub-projects:

```bash
#!/bin/bash
# execute_all_roadmaps.sh

ROADMAPS=(
  "~/projects/geometry_os/ROADMAP.md"
  "~/projects/zion/projects/eagar_ai/ROADMAP.md" 
  "~/projects/webgpu-llm/ROADMAP.md"
)

for roadmap in "${ROADMAPS[@]}"; do
  echo "Processing: $roadmap"
  python3 ~/projects/zion/projects/eagar_ai/roadmap_executor.py "$roadmap" --max-tasks 2
  echo "---"
done
```

## 9. Status Tracking

### Track Multiple Roadmaps

```bash
# Quick status check across all your projects
for roadmap in ~/projects/*/ROADMAP.md; do
  if [ -f "$roadmap" ]; then
    echo "=== $(dirname $roadmap) ==="
    python3 ~/projects/zion/projects/eagar_ai/roadmap_executor.py "$roadmap" --summary-only
    echo ""
  fi
done
```

### Generate Daily Reports

```bash
# Create a daily engineering log entry
echo "# $(date +%Y-%m-%d) Roadmap Progress" >> ~/daily_log.md
for roadmap in ~/projects/*/ROADMAP.md; do
  python3 ~/projects/zion/projects/eagar_ai/roadmap_executor.py "$roadmap" --summary-only >> ~/daily_log.md
done
```

## 10. Troubleshooting

### Tasks Not Being Executed

```bash
# Check if Ralph Loop is running
hermes cron list | grep ralph

# Check task queue
cd ~/projects/zion/projects/eagar_ai
python3 eager_queue.py list

# Check agent status
python3 eager_state.py get-progress
```

### Roadmap Parsing Issues

Ensure your roadmap uses proper markdown checklist format:
- Use `- [ ]` for pending items
- Use `- [x]` for completed items
- Use `## Phase X:` for phase organization

### Integration Problems

```bash
# Verify eager-hermes components exist
ls -la ~/projects/zion/projects/eagar_ai/*.py

# Test individual components
python3 eager_queue.py --help
python3 eager_state.py --help
```

## Key Benefits

1. **Autonomous Execution**: No manual task management
2. **Intelligent Prioritization**: Automatic task priority assignment
3. **Cross-Project**: Works with any ROADMAP.md file
4. **Quality Assurance**: Built-in testing and verification
5. **Progress Tracking**: Real-time status and metrics
6. **Safe Execution**: Docker sandbox isolation
7. **Knowledge Integration**: Obsidian vault sync

## Next Steps

1. Try with your current project roadmap
2. Set up cron for automatic execution
3. Integrate with Obsidian for progress visualization
4. Customize task types and test commands for your workflow

The autonomous system handles the heavy lifting - you focus on high-level project direction.