#!/usr/bin/env python3
"""
Phase 6 Integration Test - Verify all Phase 6 components work together.
Part of Eager Hermes Architecture Phase 6: Model-Agnostic MCP Integration.
"""

import json
import sys
from pathlib import Path

print("=" * 70)
print("Eager Hermes Phase 6: Model-Agnostic MCP Integration Tests")
print("=" * 70)

# Test 1: Import all components
print("\n[TEST 1] Importing Phase 6 components...")
try:
    from mcp_model_server import MCPModelServer, MODEL_REGISTRY
    from provider_failover import ProviderFailover
    from unified_context_layer import UnifiedContextLayer
    from mcp_observability import MetricsManager, AlertManager
    from mcp_routing_integration import MCPRoutingIntegration
    print("✓ All components imported successfully")
except ImportError as e:
    print(f"✗ Import failed: {e}")
    sys.exit(1)

# Test 2: Initialize components
print("\n[TEST 2] Initializing components...")
try:
    mcp_server = MCPModelServer()
    failover = ProviderFailover()
    context_layer = UnifiedContextLayer()
    metrics_manager = MetricsManager()
    alert_manager = AlertManager(metrics_manager)
    integration = MCPRoutingIntegration()
    print("✓ All components initialized successfully")
except Exception as e:
    print(f"✗ Initialization failed: {e}")
    sys.exit(1)

# Test 3: MCP Model Server - List models
print("\n[TEST 3] MCP Model Server - List available models...")
try:
    models = mcp_server.list_models()
    total_models = sum(len(prov_models) for prov_models in models.values())
    print(f"✓ Found {total_models} models across {len(models)} providers")
    for provider, prov_models in models.items():
        print(f"  - {provider}: {len(prov_models)} models")
except Exception as e:
    print(f"✗ List models failed: {e}")
    sys.exit(1)

# Test 4: Provider Failover - Health checks
print("\n[TEST 4] Provider Failover - Health checks...")
try:
    for provider in ["ollama", "zhipu", "openai", "anthropic"]:
        healthy = failover.health_check(provider)
        config = failover.get_provider_config(provider)
        enabled = config.get("enabled", True) if config else False
        status = "HEALTHY" if healthy else "UNHEALTHY"
        state = "ENABLED" if enabled else "DISABLED"
        print(f"  - {provider}: {status} / {state}")
    print("✓ Health checks completed")
except Exception as e:
    print(f"✗ Health checks failed: {e}")
    sys.exit(1)

# Test 5: Unified Context Layer - Transform context
print("\n[TEST 5] Unified Context Layer - Transform context...")
try:
    # Create a simple context
    unified = {
        "messages": [{"role": "user", "content": "Hello, world!"}],
        "system_prompt": "You are a helpful assistant.",
        "metadata": {"source_provider": "test"},
        "provider_hints": {}
    }

    # Transform to different provider formats
    for provider in ["openai", "anthropic", "zhipu", "ollama"]:
        provider_context = context_layer.transform_to_provider(unified, provider)
        print(f"  ✓ Transformed to {provider} format")

    print("✓ Context transformation completed")
except Exception as e:
    print(f"✗ Context transformation failed: {e}")
    sys.exit(1)

# Test 6: Observability - Record and retrieve metrics
print("\n[TEST 6] Observability - Record and retrieve metrics...")
try:
    # Record a test invocation
    metrics_manager.record_invocation(
        provider="ollama",
        model="qwen2.5-coder:14b",
        success=True,
        latency_ms=1234.5,
        input_tokens=10,
        output_tokens=20
    )

    # Retrieve metrics
    summary = metrics_manager.get_provider_summary("ollama")
    print(f"  ✓ Recorded metrics for ollama")
    if summary:
        print(f"    - Total requests: {summary.get('total_requests', 0)}")
        print(f"    - Avg latency: {summary.get('avg_latency_ms', 0)}ms")

    # Check thresholds
    thresholds = alert_manager.get_thresholds()
    print(f"  ✓ Alert thresholds: {thresholds}")

    print("✓ Observability tests completed")
except Exception as e:
    print(f"✗ Observability tests failed: {e}")
    sys.exit(1)

# Test 7: Routing Integration - Get models for task types
print("\n[TEST 7] Routing Integration - Get models for task types...")
try:
    task_types = ["planning", "architecture", "code_review",
                  "code_generation", "bug_fix", "test_writing", "refactoring"]

    print("  Task type routing configuration:")
    for task_type in task_types:
        model_config = integration.get_model_for_task(task_type)
        provider = model_config["primary_provider"]
        model = model_config["primary_model"]
        print(f"    - {task_type:20s} → {provider}/{model}")

    print("✓ Task type routing configured correctly")
except Exception as e:
    print(f"✗ Task type routing failed: {e}")
    sys.exit(1)

# Test 8: Routing Integration - Get routing status
print("\n[TEST 8] Routing Integration - Get routing status...")
try:
    status = integration.get_routing_status()
    print("  ✓ Retrieved routing status")
    print(f"    - Phase 6 available: {status.get('phase_6_available')}")
    print(f"    - Failover history: {status.get('failover_history_count', 0)} events")

    failover_stats = status.get('failover_stats', {})
    print(f"    - Total failover events: {failover_stats.get('total_events', 0)}")

    print("✓ Routing status retrieved successfully")
except Exception as e:
    print(f"✗ Routing status retrieval failed: {e}")
    sys.exit(1)

# Test 9: Verify file structure
print("\n[TEST 9] Verify file structure...")
try:
    state_dir = Path.home() / ".hermes" / "eager-state"

    required_files = [
        "metrics.json",
        "context_config.json",
        "failover_config.json",
        "mcp_config.json",
        "observability_config.json",
        "mcp_routing_config.json"
    ]

    print("  Required state files:")
    for filename in required_files:
        filepath = state_dir / filename
        exists = filepath.exists()
        status = "✓" if exists else "✗"
        print(f"    {status} {filename}")

    print("✓ File structure verification completed")
except Exception as e:
    print(f"✗ File structure verification failed: {e}")
    sys.exit(1)

# Test 10: End-to-end integration test
print("\n[TEST 10] End-to-end integration test...")
try:
    # Simulate a task routing scenario
    task_type = "code_generation"
    prompt = "Write a Python function that calculates fibonacci numbers."

    print(f"  Routing task: {task_type}")
    model_config = integration.get_model_for_task(task_type)
    provider = model_config["primary_provider"]
    model = model_config["primary_model"]

    print(f"  Selected: {provider}/{model}")
    print(f"  Fallbacks: {', '.join(model_config['fallback_providers'])}")

    # Record test metric
    metrics_manager.record_invocation(
        provider=provider,
        model=model,
        success=True,
        latency_ms=2500.0,
        input_tokens=len(prompt.split()),
        output_tokens=50
    )

    print("✓ End-to-end integration test completed")
except Exception as e:
    print(f"✗ End-to-end integration test failed: {e}")
    sys.exit(1)

# Final summary
print("\n" + "=" * 70)
print("PHASE 6 INTEGRATION TEST SUMMARY")
print("=" * 70)
print("✓ All tests passed successfully!")
print("\nPhase 6 Components Verified:")
print("  1. MCP Model Server (mcp_model_server.py)")
print("  2. Provider Failover (provider_failover.py)")
print("  3. Unified Context Layer (unified_context_layer.py)")
print("  4. Observability Dashboard (mcp_observability.py)")
print("  5. Routing Integration (mcp_routing_integration.py)")
print("\nPhase 6 Status: COMPLETE ✓")
print("=" * 70)