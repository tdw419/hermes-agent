#!/usr/bin/env python3
"""
MCP Router Integration - Connect Phase 3 routing with Phase 6 MCP integration.
Part of Eager Hermes Architecture Phase 6: Model-Agnostic MCP Integration.
"""

import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional

# Import Phase 6 components
try:
    from mcp_model_server import MCPModelServer
    from provider_failover import ProviderFailover
    from unified_context_layer import UnifiedContextLayer
    PHASE_6_AVAILABLE = True
except ImportError as e:
    PHASE_6_AVAILABLE = False
    logging.warning(f"Phase 6 components not available: {e}")

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Constants
STATE_DIR = Path.home() / ".hermes" / "eager-state"
ROUTING_CONFIG_FILE = STATE_DIR / "mcp_routing_config.json"


class MCPRoutingIntegration:
    """
    Integrates Phase 3 routing with Phase 6 MCP components.

    This class provides a unified interface for:
    - Selecting models via routing logic
    - Invoking models via MCP server with automatic failover
    - Transforming context formats across providers
    - Tracking metrics and observability
    """

    def __init__(self, config_path: Optional[Path] = None):
        """
        Initialize MCP Routing Integration.

        Args:
            config_path: Optional path to configuration file
        """
        if not PHASE_6_AVAILABLE:
            raise RuntimeError("Phase 6 components not available. Cannot initialize integration.")

        self.config_path = config_path or ROUTING_CONFIG_FILE
        self.config = self._load_config()

        # Initialize Phase 6 components
        self.mcp_server = MCPModelServer()
        self.failover = ProviderFailover()
        self.context_layer = UnifiedContextLayer()

        logger.info("MCP Routing Integration initialized successfully")

    def _load_config(self) -> Dict[str, Any]:
        """Load routing configuration."""
        default_config = {
            "task_type_routing": {
                "planning": {
                    "primary_provider": "anthropic",
                    "primary_model": "claude-3.5-sonnet",
                    "fallback_providers": ["zhipu", "openai"]
                },
                "architecture": {
                    "primary_provider": "anthropic",
                    "primary_model": "claude-3.5-sonnet",
                    "fallback_providers": ["zhipu", "openai"]
                },
                "code_review": {
                    "primary_provider": "anthropic",
                    "primary_model": "claude-3.5-sonnet",
                    "fallback_providers": ["zhipu", "openai"]
                },
                "code_generation": {
                    "primary_provider": "ollama",
                    "primary_model": "qwen2.5-coder:14b",
                    "fallback_providers": ["zhipu", "openai"]
                },
                "bug_fix": {
                    "primary_provider": "zhipu",
                    "primary_model": "glm-4.7",
                    "fallback_providers": ["ollama", "openai"]
                },
                "test_writing": {
                    "primary_provider": "ollama",
                    "primary_model": "qwen2.5-coder:14b",
                    "fallback_providers": ["zhipu"]
                },
                "refactoring": {
                    "primary_provider": "ollama",
                    "primary_model": "qwen2.5-coder:14b",
                    "fallback_providers": ["zhipu"]
                }
            },
            "default_routing": {
                "primary_provider": "ollama",
                "primary_model": "qwen2.5-coder:14b",
                "fallback_providers": ["zhipu", "openai"]
            }
        }

        if not self.config_path.exists():
            self._save_config(default_config)
            return default_config

        try:
            content = self.config_path.read_text()
            return json.loads(content)
        except Exception as e:
            logger.error(f"Failed to load routing config: {e}")
            return default_config

    def _save_config(self, config: Dict[str, Any]) -> None:
        """Save routing configuration."""
        try:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            self.config_path.write_text(json.dumps(config, indent=2))
        except Exception as e:
            logger.error(f"Failed to save routing config: {e}")

    def get_model_for_task(self, task_type: str) -> Dict[str, Any]:
        """
        Get optimal model configuration for a task type.

        Args:
            task_type: Task type (planning, architecture, code_generation, etc.)

        Returns:
            Dict with provider, model, and fallbacks
        """
        routing = self.config.get("task_type_routing", {})

        if task_type in routing:
            return routing[task_type]

        # Return default routing
        return self.config.get("default_routing", {
            "primary_provider": "ollama",
            "primary_model": "qwen2.5-coder:14b",
            "fallback_providers": ["zhipu", "openai"]
        })

    def invoke_with_routing(
        self,
        task_type: str,
        prompt: str,
        context_format: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
        max_attempts: int = 3
    ) -> Dict[str, Any]:
        """
        Invoke a model with automatic routing, failover, and context transformation.

        Args:
            task_type: Task type for routing decision
            prompt: Input prompt
            context_format: Optional target context format (openai, anthropic, zhipu, ollama)
            max_tokens: Optional max tokens
            temperature: Optional temperature
            max_attempts: Maximum failover attempts

        Returns:
            Response dict with output, metrics, and provider used
        """
        # Get routing decision
        model_config = self.get_model_for_task(task_type)
        primary_provider = model_config.get("primary_provider", "ollama")
        primary_model = model_config.get("primary_model", "qwen2.5-coder:14b")
        fallback_providers = model_config.get("fallback_providers", ["zhipu", "openai"])

        logger.info(f"Routing task '{task_type}' to {primary_provider}/{primary_model}")

        # Transform context if needed
        if context_format and context_format != primary_provider:
            # Transform prompt to target format
            unified = self.context_layer.standardize_context(prompt, primary_provider)
            prompt_dict = self.context_layer.transform_to_provider(unified, context_format)
            prompt = prompt_dict.get("prompt", prompt) if context_format == "ollama" else str(prompt_dict)

        # Build invocation request
        request = {
            "provider": primary_provider,
            "model": primary_model,
            "prompt": prompt,
            "max_tokens": max_tokens,
            "temperature": temperature
        }

        # Invoke with failover
        def invoke_func(provider: str, model: str, req: Dict[str, Any]) -> Dict[str, Any]:
            # Update request for current provider
            req["provider"] = provider
            req["model"] = model

            response = self.mcp_server.invoke_model(req)

            if not response["success"]:
                raise RuntimeError(response.get("error", "Unknown error"))

            return response

        try:
            # Use failover wrapper
            result = self.failover.invoke_with_failover(
                primary_provider,
                primary_model,
                invoke_func,
                request
            )

            return {
                "success": True,
                "output": result.get("output"),
                "provider_used": result.get("provider_used"),
                "model_used": result.get("model_used"),
                "latency_ms": result.get("latency_ms"),
                "input_tokens": result.get("input_tokens"),
                "output_tokens": result.get("output_tokens"),
                "task_type": task_type
            }

        except Exception as e:
            logger.error(f"All providers failed for task '{task_type}': {e}")

            return {
                "success": False,
                "output": None,
                "error": str(e),
                "provider_used": primary_provider,
                "model_used": primary_model,
                "latency_ms": 0,
                "task_type": task_type
            }

    def invoke_with_specific_provider(
        self,
        provider: str,
        model: str,
        prompt: str,
        context_source: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None
    ) -> Dict[str, Any]:
        """
        Invoke a specific provider/model (manual override).

        Args:
            provider: Provider name
            model: Model name
            prompt: Input prompt
            context_source: Optional source context format
            max_tokens: Optional max tokens
            temperature: Optional temperature

        Returns:
            Response dict
        """
        # Transform context if needed
        if context_source:
            unified = self.context_layer.standardize_context(prompt, context_source)
            prompt_dict = self.context_layer.transform_to_provider(unified, provider)
            prompt = prompt_dict.get("prompt", prompt) if provider == "ollama" else str(prompt_dict)

        request = {
            "provider": provider,
            "model": model,
            "prompt": prompt,
            "max_tokens": max_tokens,
            "temperature": temperature
        }

        response = self.mcp_server.invoke_model(request)

        return {
            "success": response["success"],
            "output": response.get("output"),
            "error": response.get("error"),
            "provider_used": provider,
            "model_used": model,
            "latency_ms": response.get("latency_ms"),
            "input_tokens": response.get("input_tokens"),
            "output_tokens": response.get("output_tokens")
        }

    def get_routing_status(self) -> Dict[str, Any]:
        """
        Get current routing configuration and status.

        Returns:
            Dict with routing status
        """
        provider_configs = [self.failover.get_provider_config(p) for p in ["ollama", "zhipu", "openai", "anthropic"]]
        provider_status = {
            p["name"]: {
                "healthy": self.failover.health_check(p["name"]),
                "enabled": p.get("enabled", True),
                "models": p.get("models", [])
            }
            for p in provider_configs
            if p is not None
        }
        routing_config = self.config

        return {
            "routing_config": routing_config,
            "provider_status": provider_status,
            "phase_6_available": PHASE_6_AVAILABLE,
            "failover_history_count": len(self.failover.failover_history),
            "failover_stats": self.failover.get_failover_stats()
        }


def main():
    """CLI interface for MCP Routing Integration."""
    import argparse

    parser = argparse.ArgumentParser(description="MCP Routing Integration CLI")
    subparsers = parser.add_subparsers(dest='command', help='Available commands')

    # route command
    route_parser = subparsers.add_parser('route', help='Invoke with automatic routing')
    route_parser.add_argument('task_type', help='Task type (planning, code_generation, etc.)')
    route_parser.add_argument('prompt', help='Input prompt')
    route_parser.add_argument('--format', help='Target context format')
    route_parser.add_argument('--max-tokens', type=int, help='Max tokens')
    route_parser.add_argument('--temperature', type=float, help='Temperature')
    route_parser.add_argument('--max-attempts', type=int, default=3, help='Max failover attempts')

    # invoke command
    invoke_parser = subparsers.add_parser('invoke', help='Invoke specific provider')
    invoke_parser.add_argument('provider', help='Provider name')
    invoke_parser.add_argument('model', help='Model name')
    invoke_parser.add_argument('prompt', help='Input prompt')
    invoke_parser.add_argument('--context-source', help='Source context format')
    invoke_parser.add_argument('--max-tokens', type=int, help='Max tokens')
    invoke_parser.add_argument('--temperature', type=float, help='Temperature')

    # get-model command
    model_parser = subparsers.add_parser('get-model', help='Get model for task type')
    model_parser.add_argument('task_type', help='Task type')

    # status command
    status_parser = subparsers.add_parser('status', help='Get routing status')

    args = parser.parse_args()

    if not PHASE_6_AVAILABLE:
        print("Error: Phase 6 components not available.")
        return

    try:
        integration = MCPRoutingIntegration()

        if args.command == 'route':
            result = integration.invoke_with_routing(
                task_type=args.task_type,
                prompt=args.prompt,
                context_format=args.format,
                max_tokens=args.max_tokens,
                temperature=args.temperature,
                max_attempts=args.max_attempts
            )

            if result["success"]:
                print(f"Output: {result['output']}")
                print(f"\nProvider: {result['provider_used']}/{result['model_used']}")
                print(f"Latency: {result['latency_ms']:.1f}ms")
                print(f"Tokens: {result['input_tokens']} in, {result['output_tokens']} out")
            else:
                print(f"Error: {result['error']}")

        elif args.command == 'invoke':
            result = integration.invoke_with_specific_provider(
                provider=args.provider,
                model=args.model,
                prompt=args.prompt,
                context_source=args.context_source,
                max_tokens=args.max_tokens,
                temperature=args.temperature
            )

            if result["success"]:
                print(f"Output: {result['output']}")
                print(f"\nLatency: {result['latency_ms']:.1f}ms")
                print(f"Tokens: {result['input_tokens']} in, {result['output_tokens']} out")
            else:
                print(f"Error: {result['error']}")

        elif args.command == 'get-model':
            model_config = integration.get_model_for_task(args.task_type)
            print(json.dumps(model_config, indent=2))

        elif args.command == 'status':
            status = integration.get_routing_status()
            print(json.dumps(status, indent=2))

        else:
            parser.print_help()

    except Exception as e:
        print(f"Error: {e}")


if __name__ == "__main__":
    main()