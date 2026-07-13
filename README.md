# Eager Hermes

Transform Hermes from a "needy" assistant into an "eager" autonomous agent system that executes multi-phase projects without human intervention.

## The Problem: Needy AI

Traditional AI assistants suffer from **needy behavior**:

- **Phase-Checking Hesitation**: Executes small tasks then stops to ask "should I proceed?"
- **Interruption Loop**: Halts at every decision fork for human validation
- **Context Bleed**: Conversation history floods with repetitive "looks good" responses
- **Token Waste**: 40-60% of tokens spent on filler validation text

This pattern forces the user to act as a "prompt operator" rather than a project architect.

## The Solution: Eager AI

**Eager Hermes** implements **loop engineering** - building autonomous systems that drive the agent, not prompting it.

### Core Principles

1. **Ralph Loop Pattern**: Forced amnesia - each iteration starts fresh, progress persisted externally
2. **Test-Gated Verification**: No completion without passing automated tests
3. **Worker-Reviewer Split**: Separate models for authoring vs reviewing
4. **Context Compaction**: Reset at 40-50% utilization, state captured externally
5. **Model-Agnostic Routing**: Decouple from specific providers for failover capability

## Architecture

### Real Ralph Loop (Agent-Based)

The Ralph Loop runs **inside an agent**, not as a subprocess:

```
1. Agent reads next-task from eager_state.py CLI
2. Agent gets task details (description, test_command)
3. Agent marks task IN_PROGRESS
4. Agent executes task using available tools
5. Agent runs test_command for verification
6. Agent marks task COMPLETED and writes receipt
7. Agent exits (forced amnesia - next cron run starts fresh)
```

**Why this matters**: The agent can use `terminal`, `file`, `coding`, `delegate_task` tools - a subprocess cannot.

### State Management CLI (`eager_state.py`)

All state operations go through this CLI:

```bash
# Get next pending task
python3 eager_state.py next-task
# Output: TASK_003

# Get task details
python3 eager_state.py get-task TASK_003
# Output: {"priority": 1, "description": "...", "test_command": "pytest -v"}

# Update status
python3 eager_state.py update-status TASK_003 COMPLETED

# Write receipt
python3 eager_state.py write-receipt TASK_003 COMPLETED --output "Task completed"

# Get current state
python3 eager_state.py current-state
```

### State Files

All state persisted externally in `~/.hermes/eager-state/`:

```
~/.hermes/eager-state/
├── task_queue.md      # PRD-style task definitions
├── progress.txt       # Completed/in-progress/pending tasks
├── checkpoint.md      # Context summaries for session handoff
├── receipts/          # Verification receipts per completed task
├── provider_metrics.json     # Provider performance metrics
├── provider_health.json      # Provider health status
├── opportunity_log.json      # Opportunity discovery log
└── opportunity_conversion.json  # Opportunity-to-task tracking
```

### Task Format

Tasks defined in `task_queue.md`:

```markdown
### TASK_003
- **Priority**: 1
- **Type**: code_generation
- **Description**: Create test_discovery.py skill
- **Dependencies**: None
- **Receipt Criteria**: test_discovery.py exists and passes basic tests
- **Test Command**: `python3 -m py_compile test_discovery.py`
- **Created**: 2026-07-13T15:10:00.000000Z
```

### Progress Tracking

`progress.txt` format:

```
TASK_001: COMPLETED 2026-07-13T15:04:45Z receipt://TASK_001
TASK_002: COMPLETED 2026-07-13T15:05:13Z receipt://TASK_002
TASK_003: IN_PROGRESS started=2026-07-13T15:10:00Z
TASK_004: PENDING priority=2
TASK_005: PENDING priority=3
```

## Components

### Phase 1: Ralph Loop Foundation ✓ COMPLETE

State tracking infrastructure and agent-based execution pattern.

**Components**:
- `eager_state.py` - Atomic state management CLI
- `eager_queue.py` - Task queue management
- Cron job 9e5535df4324 (7min intervals)

### Phase 2: Test-Gated Delegation Wrapper ✓ COMPLETE

Autonomous fix loops - agent self-corrects without human intervention.

**Components**:
- `delegate_test_gate.py` - Auto-fix loops with test verification
- `test_discovery.py` - Multi-language test discovery (pytest, npm, cargo, go, make)

**Usage**:
```python
from delegate_test_gate import delegate_with_test_gate

result = delegate_with_test_gate(
    task_description="Implement user authentication",
    test_command="pytest tests/test_auth.py -v",
    max_attempts=3
)
```

### Phase 3: Model Routing Layer ✓ COMPLETE

Separate orchestration from execution for cost efficiency.

**Components**:
- `model_routing.py` - Task-type-based model routing
- 3-tier configuration (orchestrator, executor, fallback)
- Task type taxonomy (7 categories)
- Complexity estimation (1-10 scale)

**Usage**:
```bash
# Route a task
python3 model_routing.py route "Generate Python code for API"

# Classify task
python3 model_routing.py classify "Write documentation"

# Estimate complexity
python3 model_routing.py complexity "Build distributed system"

# List models
python3 model_routing.py list
```

### Phase 4: Worker-Reviewer Cron Loop ✓ COMPLETE

Dual-agent architecture with independent verification.

**Components**:
- Drafter cron job (ad549875b2f4) - every 5 minutes
- Reviewer cron job (57da9f5f8d00) - every 7 minutes
- `eager_approve.py` - Manual override mechanism

**Workflow**:
1. Drafter picks next pending task, executes, creates draft PR
2. Reviewer polls for UNDER_REVIEW tasks, runs tests + review
3. On pass: merges PR, marks COMPLETED
4. On fail: rejects PR with feedback, returns to PENDING

### Phase 5: Context Compaction Engine ✓ COMPLETE

Automatic session resets at context thresholds to prevent degradation.

**Components**:
- `context_monitor.py` - Token usage tracking and compaction triggers
- `session_handoff.py` - Seamless session handoff with checkpoint loading
- `context_cache.py` - Efficient prompt caching (30-minute TTL)

**Usage**:
```python
from context_monitor import ContextMonitor
from session_handoff import SessionHandoff
from context_cache import ContextCache

# Monitor context usage
monitor = ContextMonitor()
if monitor.should_compact():
    # Handoff to fresh session
    handoff = SessionHandoff()
    handoff.handoff_session()

# Use caching
cache = ContextCache()
cache.store("key", "value")
value = cache.retrieve("key")
```

### Phase 6: Model-Agnostic MCP Integration ✓ COMPLETE

Decouple Hermes from specific model providers for failover capability.

**Components**:
- `mcp_model_server.py` - MCP protocol implementation (4 providers, 6 models)
- `provider_failover.py` - Automatic failover with health checks
- `unified_context_layer.py` - Context standardization across providers
- `mcp_observability.py` - Metrics collection, aggregation, alerting
- `provider_observability.py` - Provider-level metrics tracking
- `mcp_routing_integration.py` - Unified routing + failover integration

**Usage**:
```bash
# Check provider health
python3 mcp_observability.py health

# View metrics
python3 mcp_observability.py view

# Get provider status
python3 mcp_model_server.py provider-status

# Route with MCP
python3 mcp_routing_integration.py route "Generate code"

# Provider observability
python3 provider_observability.py health --provider ollama
python3 provider_observability.py metrics --format prometheus
```

**Features**:
- Automatic provider failover on failure
- Health checking before invocations
- Unified context format across OpenAI, Anthropic, Zhipu, Ollama
- Latency tracking (avg, p50, p95, p99)
- Success/error rate monitoring
- Prometheus metrics export
- Cost tracking per provider

### Phase 7: Advanced Agent Patterns ⚙️ IN PROGRESS

**Phase 7.1 ✓ COMPLETE**: Opportunity Finder Integration

**Components**:
- `opportunity_integration.py` - Auto-discovery and task generation from telemetry
- `opportunity_finder.py` - Analyzes session logs, errors, telemetry

**Usage**:
```bash
# Run opportunity discovery
python3 opportunity_integration.py run --max 10

# Get conversion stats
python3 opportunity_integration.py stats

# View recent opportunities
python3 opportunity_integration.py recent --hours 24
```

**Features**:
- Automatic opportunity discovery from telemetry
- Hash-based deduplication (7-day window)
- Priority calculation using impact + feasibility scoring
- Conversion tracking: opportunity-to-task metrics
- Resolution time tracking
- Cron-ready for periodic execution

**Phase 7.2 ✓ COMPLETE**: Obsidian Workflow Integration

**Components**:
- `obsidian_sync.py` - Auto-generates project tracking canvas pages and markdown logs
- `obsidian_context.py` - Loads vault link graph, backlinks, and tags

**Usage**:
```bash
# Sync all state to Obsidian vault
python3 obsidian_sync.py

# Sync only status page
python3 obsidian_sync.py --status-only

# Sync only daily log
python3 obsidian_sync.py --daily-only

# Sync only canvas files
python3 obsidian_sync.py --canvases-only

# Load Obsidian context
python3 obsidian_context.py my-world
python3 obsidian_context.py today
python3 obsidian_context.py close "agent patterns"
python3 obsidian_context.py challenge "autonomous systems"
python3 obsidian_context.py connect "hermes" "agents"
```

**Features**:
- Vault exporter updates `Hermes Agent/` folder in vault
- Canvas generation maps task_queue.md dependencies visually
- Daily log appends metrics from provider_metrics.json and receipts
- Slash commands: /my-world, /today, /close, /challenge, /connect
- Link graph and backlink analysis for context loading

**Phase 7.3 ✓ COMPLETE**: Docker Sandbox Isolation

**Components**:
- `docker_sandbox.py` - Docker container isolation for delegate_task executions

**Usage**:
```bash
# Run a command in sandbox
python3 docker_sandbox.py run -- echo "Hello, World!"

# Run a test command
python3 docker_sandbox.py test "pytest -v tests/"

# Run a Python script
python3 docker_sandbox.py script myscript.py --arg1 value1

# Clean up Docker resources
python3 docker_sandbox.py cleanup

# Get Docker statistics
python3 docker_sandbox.py stats
```

**Features**:
- Isolated container execution with workspace mounting
- Read-only state directory mounting
- Network isolation (default: none)
- Timeout protection (default: 300s)
- Automatic sandbox image building
- Container cleanup and resource management
- Task execution wrapper with verification suites

**Phase 7.4 ✓ COMPLETE**: Advanced Verification

**Components**:
- `advanced_verification.py` - AST validation, security scanning, and visual regression testing

**Usage**:
```bash
# Run full verification suite
python3 advanced_verification.py verify

# Verify specific task with advanced checks
python3 advanced_verification.py task TASK_018 "python3 -m py_compile obsidian_sync.py" --checks ast_validation security_scan

# Run AST validation on a file
python3 advanced_verification.py ast eager_state.py

# Run security scan
python3 advanced_verification.py security

# Capture screenshot (requires selenium)
python3 advanced_verification.py screenshot http://localhost:9119 screenshot.png
```

**Features**:
- AST validation: syntax, structure, and security pattern detection
- Security scanning: SAST, secrets detection, dependency audit
- Visual regression: screenshot comparison with tolerance thresholds
- Headless browser integration for UI testing
- Comprehensive verification reports with severity classification
- Integration with task completion workflow

## Quick Start

### 1. Add a Task

```bash
python3 eager_queue.py add \
  --priority 1 \
  --type code_generation \
  --description "Implement user authentication endpoint" \
  --receipt "auth.py exists with login function" \
  --test "pytest tests/test_auth.py -v"
```

### 2. List Tasks

```bash
python3 eager_queue.py list
```

### 3. Run Ralph Loop Manually

As an agent, run this workflow:

```python
# 1. Get next task
task_id = terminal("python3 eager_state.py next-task")
if not task_id:
    return "No pending tasks"

# 2. Get task details
task_json = terminal(f"python3 eager_state.py get-task {task_id}")
task = json.loads(task_json)

# 3. Mark IN_PROGRESS
terminal(f"python3 eager_state.py update-status {task_id} IN_PROGRESS")

# 4. Execute the task
# Use your tools to complete task['description']

# 5. Run test
test_result = terminal(task['test_command'])

# 6. Complete
status = "COMPLETED" if test_result.exit_code == 0 else "FAILED"
terminal(f"python3 eager_state.py update-status {task_id} {status}")
terminal(f"python3 eager_state.py write-receipt {task_id} {status}")
```

### 4. Schedule via Cron

```bash
# Ralph Loop cron (already scheduled for you)
# Job ID: 9e5535df4324, Schedule: Every 7 minutes

# Worker-Reviewer loop (already scheduled)
# Drafter: ad549875b2f4, Schedule: Every 5 minutes
# Reviewer: 57da9f5f8d00, Schedule: Every 7 minutes
```

Check status:
```bash
hermes cron list | grep eager
```

## MCP Integration

### Provider Failover

```python
from provider_failover import ProviderFailover
from mcp_model_server import MCPModelServer

failover = ProviderFailover()
mcp_server = MCPModelServer()

def invoke_function(provider, model, request):
    response = mcp_server.invoke_model({
        "provider": provider,
        "model": model,
        "prompt": request["description"],
        "max_tokens": request.get("max_tokens", 2000)
    })
    if not response["success"]:
        raise Exception(response.get("error"))
    return response

result = failover.invoke_with_failover(
    primary_provider="ollama",
    primary_model="qwen2.5-coder:14b",
    invoke_func=invoke_function,
    request={"description": "Generate Python code"}
)
```

### Provider Observability

```python
from provider_observability import ProviderObservability

obs = ProviderObservability()

# Record invocation
obs.record_invocation(
    provider="ollama",
    model="qwen2.5-coder:14b",
    success=True,
    latency_ms=250.0,
    cost_usd=0.0,
    error_type=None
)

# Check health
health = obs.check_provider_health("ollama")
print(f"Healthy: {health.healthy}")
print(f"Success Rate: {health.success_rate:.2%}")
print(f"Avg Latency: {health.avg_latency_ms:.2f}ms")

# Get metrics
metrics = obs.get_provider_metrics("ollama")
print(f"Total Requests: {metrics.total_requests}")
print(f"P95 Latency: {metrics.p95_latency_ms:.2f}ms")
```

### Opportunity Integration

```python
from opportunity_integration import OpportunityIntegration

integration = OpportunityIntegration()

# Run opportunity discovery
stats = integration.run(max_opportunities=10)
print(f"Generated {stats['tasks_generated']} tasks")

# Get conversion statistics
conversion_stats = integration.get_conversion_stats()
print(f"Conversion Rate: {conversion_stats['conversion_rate']:.2%}")
print(f"Avg Resolution Time: {conversion_stats['average_resolution_time_hours']:.2f}h")

# View recent opportunities
recent = integration.get_recent_opportunities(hours=24)
for opp in recent:
    print(f"- {opp['title']} (task: {opp['task_id']})")
```

## Testing

Run the comprehensive integration test suite:

```bash
# Run all tests
python3 -m pytest test_eager_integration.py -v

# Run specific test class
python3 -m pytest test_eager_integration.py::TestMcpObservability -v

# Run specific test
python3 -m pytest test_eager_integration.py::TestModelRouting::test_task_classification -v
```

**Test Coverage**:
- MCP observability tracking
- Provider observability metrics
- Model routing with MCP integration
- Provider failover
- Context cache operations
- End-to-end workflows
- Error handling
- Performance characteristics

## Receipts

Each completed task generates a receipt in `receipts/`:

```markdown
# Receipt: TASK_003

**Task ID**: TASK_003
**Timestamp**: 2026-07-13T15:23:00Z
**Status**: COMPLETED

## Task Details

- **Priority**: 1
- **Type**: code_generation
- **Description**: Create test_discovery.py skill

## Execution Output

Created test_discovery.py with pytest, npm test, cargo test, go test detection.
All tests passing.
```

## Success Metrics

Track these metrics to measure eagerness:

| Metric | Target | Description |
|--------|--------|-------------|
| Autonomy Ratio | >80% | Tasks completed without human intervention |
| Context Efficiency | >60% | Output tokens / Total tokens |
| Fix Success Rate | >70% | Tasks fixed by auto-loop / Total failed tasks |
| Session Health | >95% | Sessions reset cleanly / Total sessions |
| Cost Efficiency | >80% | Executor model tokens / Total tokens |
| Failover Success | >90% | Tasks completed after failover / Total failover events |
| Opportunity Conversion | >60% | Opportunities converted to completed tasks |

## Anti-Patterns to Avoid

1. **Micro-managing prompts**: Don't ask "should I proceed?" - just execute
2. **Context bloat**: Never carry entire conversation history - use state files
3. **Single-model bias**: Don't use same model for planning AND execution
4. **Ungated execution**: Never mark task complete without test verification
5. **Provider lock-in**: Never hardcode specific model endpoints
6. **Manual triage**: Don't require human to categorize or route tasks

## Roadmap

### Phase 1: Ralph Loop Foundation ✓ COMPLETE

State tracking infrastructure and agent-based execution pattern.

### Phase 2: Test-Gated Delegation Wrapper ✓ COMPLETE

Autonomous fix loops - agent self-corrects without human intervention.

### Phase 3: Model Routing Layer ✓ COMPLETE

Separate orchestration from execution for cost efficiency.

### Phase 4: Worker-Reviewer Cron Loop ✓ COMPLETE

Dual-agent architecture with independent verification.

### Phase 5: Context Compaction Engine ✓ COMPLETE

Automatic session resets at context thresholds.

### Phase 6: Model-Agnostic MCP Integration ✓ COMPLETE

Decouple Hermes from specific model providers for failover capability.

### Phase 7: Advanced Agent Patterns ⚙️ IN PROGRESS

- ✓ 7.1: Opportunity Finder Integration
- [ ] 7.2: Obsidian Workflow Integration
- [ ] 7.3: Docker Sandbox Isolation
- [ ] 7.4: Advanced Verification

**Progress**: 86% complete (6/7 phases done, Phase 7.1 complete)

## Current Status (2026-07-13)

**Phase 1**: COMPLETE ✓
- Ralph Loop foundation working
- Task queue management operational
- Cron job scheduled (7min intervals)
- eager_state.py CLI for atomic operations

**Phase 2**: COMPLETE ✓
- Test-gated delegation wrapper created
- Test discovery skill implemented
- Multi-language support (pytest, npm, cargo, go, make)

**Phase 3**: COMPLETE ✓
- Model routing layer created
- 3-tier configuration (orchestrator, executor, fallback)
- Task type taxonomy with 7 categories
- Complexity estimation (1-10 scale)

**Phase 4**: COMPLETE ✓
- Worker-Reviewer cron loop operational
- Drafter and reviewer jobs scheduled
- eager_approve.py for manual override
- 5 tasks completed via autonomous loop

**Phase 5**: COMPLETE ✓
- Context monitoring system implemented
- Session handoff with checkpoints
- Context caching with 30-minute TTL

**Phase 6**: COMPLETE ✓
- MCP model server with 4 providers
- Provider failover with health checks
- Unified context layer
- Observability dashboard
- Provider-level metrics tracking

**Phase 7**: IN PROGRESS
- ✓ 7.1: Opportunity finder integration complete
- [ ] 7.2-7.4: Obsidian, Docker sandbox, advanced verification

## File Structure

```
eagar_ai/
├── ROADMAP.md                       # Implementation roadmap
├── README.md                        # This file
├── STATE.md                         # Current project state
├── eager_state.py                   # State management CLI (atomic operations)
├── eager_queue.py                   # Task queue management CLI
├── eager_approve.py                 # Manual override mechanism
├── delegate_test_gate.py            # Test-gated delegation wrapper
├── test_discovery.py                # Multi-language test discovery
├── model_routing.py                 # Model routing layer
├── context_monitor.py               # Context usage monitoring
├── session_handoff.py               # Session handoff with checkpoints
├── context_cache.py                 # Efficient prompt caching
├── mcp_model_server.py              # MCP protocol implementation
├── provider_failover.py             # Provider failover logic
├── unified_context_layer.py         # Context standardization
├── mcp_observability.py             # Metrics collection and alerting
├── provider_observability.py        # Provider-level metrics
├── mcp_routing_integration.py       # Unified routing + failover
├── opportunity_finder.py            # Opportunity discovery
├── opportunity_integration.py       # Opportunity-to-task integration
├── test_eager_integration.py        # Comprehensive integration tests
└── test_phase_6.py                  # Phase 6 integration tests
```

## Cron Jobs

### Ralph Loop
- **Job ID**: 9e5535df4324
- **Schedule**: Every 7 minutes
- **Model**: qwen2.5-coder:14b (Ollama)
- **Toolsets**: terminal, file, coding

### Worker-Reviewer Loop
- **Drafter**: ad549875b2f4 (every 5 minutes)
- **Reviewer**: 57da9f5f8d00 (every 7 minutes)

## References

- [Needy Versus Eager AI Agents](https://hermes-agent.nousresearch.com/docs/research/needy-eager) - Research document
- [Loop Engineering](https://saulius.io/blog/loop-engineering-systems-that-drive-agents) - Designing systems that drive agents
- [Ralph Loop](https://goose-docs.ai/docs/tutorials/ralph-loop/) - Continuous autonomy pattern
- [MCP Protocol](https://modelcontextprotocol.io/) - Model Context Protocol

## License

MIT License - Hermes Agent Project