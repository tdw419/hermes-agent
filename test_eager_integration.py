#!/usr/bin/env python3
"""
Integration Tests for Eager Hermes Autonomous System
Tests all major components and end-to-end workflows
"""

import pytest
import json
import tempfile
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import Mock, patch, MagicMock
import sys

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))


class TestMcpObservability:
    """Test MCP observability component"""

    def test_metrics_manager_initialization(self):
        """Test MetricsManager can be initialized"""
        from mcp_observability import MetricsManager
        manager = MetricsManager()
        assert manager is not None

    def test_record_invocation(self):
        """Test recording model invocations"""
        from mcp_observability import MetricsManager
        manager = MetricsManager()

        manager.record_invocation(
            provider="test_provider",
            model="test_model",
            success=True,
            latency_ms=150.0,
            error_type=None
        )

        metrics = manager.get_aggregated_metrics()
        assert metrics["total_requests"] == 1
        assert metrics["successful_requests"] == 1

    def test_failed_invocation_recording(self):
        """Test recording failed invocations"""
        from mcp_observability import MetricsManager
        manager = MetricsManager()

        manager.record_invocation(
            provider="test_provider",
            model="test_model",
            success=False,
            latency_ms=200.0,
            error_type="timeout"
        )

        metrics = manager.get_aggregated_metrics()
        assert metrics["failed_requests"] == 1


class TestProviderObservability:
    """Test provider observability component"""

    def test_provider_observability_initialization(self):
        """Test ProviderObservability can be initialized"""
        from provider_observability import ProviderObservability

        with tempfile.TemporaryDirectory() as tmpdir:
            obs = ProviderObservability(config_path=Path(tmpdir) / "config.json")
            assert obs is not None

    def test_record_provider_invocation(self):
        """Test recording provider invocations"""
        from provider_observability import ProviderObservability

        with tempfile.TemporaryDirectory() as tmpdir:
            obs = ProviderObservability(config_path=Path(tmpdir) / "config.json")

            obs.record_invocation(
                provider="ollama",
                model="qwen2.5-coder:14b",
                success=True,
                latency_ms=250.0,
                cost_usd=0.0,
                error_type=None
            )

            metrics = obs.get_provider_metrics("ollama")
            assert metrics is not None
            assert metrics.total_requests == 1
            assert metrics.successful_requests == 1

    def test_provider_health_check(self):
        """Test provider health status checking"""
        from provider_observability import ProviderObservability

        with tempfile.TemporaryDirectory() as tmpdir:
            obs = ProviderObservability(config_path=Path(tmpdir) / "config.json")

            # Record some successful invocations
            for _ in range(10):
                obs.record_invocation(
                    provider="test_provider",
                    model="test_model",
                    success=True,
                    latency_ms=100.0,
                    cost_usd=0.01,
                    error_type=None
                )

            health = obs.check_provider_health("test_provider")
            assert health.healthy == True
            assert health.success_rate > 0.9


class TestModelRouting:
    """Test model routing component"""

    def test_task_classification(self):
        """Test task type classification"""
        from model_routing import classify_task

        result = classify_task("Generate Python code for data analysis")
        assert "code_generation" in result or "coding" in result

    def test_complexity_estimation(self):
        """Test complexity estimation"""
        from model_routing import estimate_complexity

        simple_task = "Hello world"
        complex_task = "Build a complete distributed system with microservices"

        simple_score = estimate_complexity(simple_task)
        complex_score = estimate_complexity(complex_task)

        assert complex_score > simple_score

    def test_route_task(self):
        """Test basic task routing"""
        from model_routing import route_task

        result = route_task(
            description="Generate a Python function to sort a list",
            task_type="code_generation",
            complexity=3,
            cost_budget=0.05
        )

        assert "model" in result
        assert "provider" in result
        assert "reason" in result

    def test_list_models(self):
        """Test listing available models"""
        from model_routing import list_models

        models = list_models()
        assert isinstance(models, list)
        assert len(models) > 0


class TestProviderFailover:
    """Test provider failover component"""

    def test_failover_initialization(self):
        """Test ProviderFailover can be initialized"""
        from provider_failover import ProviderFailover

        with tempfile.TemporaryDirectory() as tmpdir:
            failover = ProviderFailover(config_path=Path(tmpdir) / "config.json")
            assert failover is not None

    def test_get_primary_provider(self):
        """Test getting primary provider"""
        from provider_failover import ProviderFailover

        with tempfile.TemporaryDirectory() as tmpdir:
            failover = ProviderFailover(config_path=Path(tmpdir) / "config.json")
            primary = failover.get_primary_provider("ollama")
            # Should return something, even if it's the original provider
            assert primary is not None


class TestContextCache:
    """Test context cache component"""

    def test_cache_initialization(self):
        """Test ContextCache can be initialized"""
        from context_cache import ContextCache

        with tempfile.TemporaryDirectory() as tmpdir:
            cache = ContextCache(cache_dir=Path(tmpdir) / "cache")
            assert cache is not None

    def test_store_and_retrieve(self):
        """Test storing and retrieving cache entries"""
        from context_cache import ContextCache

        with tempfile.TemporaryDirectory() as tmpdir:
            cache = ContextCache(cache_dir=Path(tmpdir) / "cache")

            test_key = "test_key"
            test_value = "test_value"

            cache.store(test_key, test_value)
            retrieved = cache.retrieve(test_key)

            assert retrieved == test_value

    def test_cache_hit(self):
        """Test cache hit tracking"""
        from context_cache import ContextCache

        with tempfile.TemporaryDirectory() as tmpdir:
            cache = ContextCache(cache_dir=Path(tmpdir) / "cache")

            cache.store("key1", "value1")
            cache.retrieve("key1")

            stats = cache.get_stats()
            assert stats["cache_hits"] == 1

    def test_cache_miss(self):
        """Test cache miss tracking"""
        from context_cache import ContextCache

        with tempfile.TemporaryDirectory() as tmpdir:
            cache = ContextCache(cache_dir=Path(tmpdir) / "cache")

            cache.retrieve("nonexistent_key")

            stats = cache.get_stats()
            assert stats["cache_misses"] == 1


class TestEagerState:
    """Test eager state management component"""

    def test_state_initialization(self):
        """Test EagerState can be initialized"""
        from eager_state import EagerState

        with tempfile.TemporaryDirectory() as tmpdir:
            state = EagerState(state_dir=Path(tmpdir) / "state")
            assert state is not None

    def test_get_current_state(self):
        """Test getting current state"""
        from eager_state import EagerState

        with tempfile.TemporaryDirectory() as tmpdir:
            state = EagerState(state_dir=Path(tmpdir) / "state")
            current_state = state.get_current_state()

            assert isinstance(current_state, dict)


class TestOpportunityIntegration:
    """Test opportunity integration component"""

    def test_opportunity_integration_initialization(self):
        """Test OpportunityIntegration can be initialized"""
        from opportunity_integration import OpportunityIntegration

        with tempfile.TemporaryDirectory() as tmpdir:
            integration = OpportunityIntegration(config_path=Path(tmpdir) / "config.json")
            assert integration is not None

    def test_conversion_stats(self):
        """Test getting conversion statistics"""
        from opportunity_integration import OpportunityIntegration

        with tempfile.TemporaryDirectory() as tmpdir:
            integration = OpportunityIntegration(config_path=Path(tmpdir) / "config.json")
            stats = integration.get_conversion_stats()

            assert "total_opportunities" in stats
            assert "tasks_generated" in stats
            assert "conversion_rate" in stats


class TestEndToEndWorkflow:
    """Test end-to-end workflows"""

    def test_complete_routing_workflow(self):
        """Test complete routing workflow with observability"""
        from model_routing import route_task
        from provider_observability import ProviderObservability

        with tempfile.TemporaryDirectory() as tmpdir:
            obs = ProviderObservability(config_path=Path(tmpdir) / "config.json")

            # Route a task
            routing_result = route_task(
                description="Write a Python function to parse JSON",
                task_type="code_generation",
                complexity=4,
                cost_budget=0.03
            )

            # Record metrics
            obs.record_invocation(
                provider=routing_result.get("provider", "test"),
                model=routing_result.get("model", "test_model"),
                success=True,
                latency_ms=300.0,
                cost_usd=0.02,
                error_type=None
            )

            # Verify metrics were recorded
            metrics = obs.get_provider_metrics(routing_result.get("provider", "test"))
            assert metrics is not None if routing_result.get("provider") else True

    def test_cache_and_routing_workflow(self):
        """Test workflow combining caching and routing"""
        from model_routing import route_task
        from context_cache import ContextCache

        with tempfile.TemporaryDirectory() as tmpdir:
            cache = ContextCache(cache_dir=Path(tmpdir) / "cache")

            task_description = "Generate a REST API endpoint"
            cache_key = f"routing:{hash(task_description)}"

            # Check cache first
            cached_result = cache.retrieve(cache_key)

            if not cached_result:
                # Route task if not cached
                routing_result = route_task(
                    description=task_description,
                    task_type="code_generation",
                    complexity=5,
                    cost_budget=0.05
                )
                cache.store(cache_key, routing_result)

            # Verify we can retrieve from cache
            result = cache.retrieve(cache_key)
            assert result is not None


class TestErrorHandling:
    """Test error handling in components"""

    def test_mcp_observability_handles_errors(self):
        """Test MCP observability handles errors gracefully"""
        from mcp_observability import MetricsManager
        manager = MetricsManager()

        # Should not crash with None values
        manager.record_invocation(
            provider=None,
            model=None,
            success=False,
            latency_ms=0,
            error_type="test_error"
        )

    def test_provider_observability_handles_invalid_metrics(self):
        """Test provider observability handles invalid metrics"""
        from provider_observability import ProviderObservability

        with tempfile.TemporaryDirectory() as tmpdir:
            obs = ProviderObservability(config_path=Path(tmpdir) / "config.json")

            # Should handle non-existent provider gracefully
            metrics = obs.get_provider_metrics("nonexistent_provider")
            assert metrics is None

    def test_context_cache_handles_missing_keys(self):
        """Test context cache handles missing keys gracefully"""
        from context_cache import ContextCache

        with tempfile.TemporaryDirectory() as tmpdir:
            cache = ContextCache(cache_dir=Path(tmpdir) / "cache")

            # Should return None for missing keys
            result = cache.retrieve("nonexistent_key")
            assert result is None


class TestPerformance:
    """Test performance characteristics"""

    def test_cache_performance(self):
        """Test cache performance with multiple operations"""
        from context_cache import ContextCache
        import time

        with tempfile.TemporaryDirectory() as tmpdir:
            cache = ContextCache(cache_dir=Path(tmpdir) / "cache")

            # Store 100 items
            start_time = time.time()
            for i in range(100):
                cache.store(f"key_{i}", f"value_{i}")
            store_time = time.time() - start_time

            # Retrieve 100 items
            start_time = time.time()
            for i in range(100):
                cache.retrieve(f"key_{i}")
            retrieve_time = time.time() - start_time

            # Should be reasonably fast
            assert store_time < 5.0
            assert retrieve_time < 1.0

    def test_observability_performance(self):
        """Test observability performance with many records"""
        from provider_observability import ProviderObservability
        import time

        with tempfile.TemporaryDirectory() as tmpdir:
            obs = ProviderObservability(config_path=Path(tmpdir) / "config.json")

            # Record 1000 invocations
            start_time = time.time()
            for i in range(1000):
                obs.record_invocation(
                    provider="test_provider",
                    model="test_model",
                    success=i % 10 != 0,  # 90% success rate
                    latency_ms=100.0 + i * 0.1,
                    cost_usd=0.01,
                    error_type=None if i % 10 != 0 else "timeout"
                )
            record_time = time.time() - start_time

            # Should be reasonably fast
            assert record_time < 10.0

            # Verify metrics were calculated correctly
            metrics = obs.get_provider_metrics("test_provider")
            assert metrics is not None
            assert metrics.total_requests == 1000


if __name__ == "__main__":
    pytest.main([__file__, "-v"])