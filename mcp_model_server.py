#!/usr/bin/env python3
"""
MCP Model Server - Abstract model endpoints behind MCP protocol.
Part of Eager Hermes Architecture Phase 6: Model-Agnostic MCP Integration.
"""

import json
import logging
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, TypedDict

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Import observability
try:
    from mcp_observability import MetricsManager
    OBSERVABILITY_AVAILABLE = True
except ImportError:
    OBSERVABILITY_AVAILABLE = False

# Constants
STATE_DIR = Path.home() / ".hermes" / "eager-state"
MCP_CONFIG_FILE = STATE_DIR / "mcp_config.json"
MCP_LOG = STATE_DIR / "mcp_server.log"


class ModelInfo(TypedDict):
    """Information about a model."""
    provider: str
    model_name: str
    context_window: int
    supports_streaming: bool
    cost_per_1k_tokens: Optional[float]


class ModelInvocationRequest(TypedDict):
    """Request to invoke a model."""
    provider: str
    model: str
    prompt: str
    max_tokens: Optional[int]
    temperature: Optional[float]
    stream: Optional[bool]


class ModelInvocationResponse(TypedDict):
    """Response from model invocation."""
    success: bool
    output: Optional[str]
    input_tokens: Optional[int]
    output_tokens: Optional[int]
    error: Optional[str]
    provider_used: str
    model_used: str
    latency_ms: float


# Model registry with known providers and models
MODEL_REGISTRY: Dict[str, Dict[str, ModelInfo]] = {
    "openai": {
        "gpt-4o-mini": {
            "provider": "openai",
            "model_name": "gpt-4o-mini",
            "context_window": 128000,
            "supports_streaming": True,
            "cost_per_1k_tokens": 0.15
        },
        "gpt-4o": {
            "provider": "openai",
            "model_name": "gpt-4o",
            "context_window": 128000,
            "supports_streaming": True,
            "cost_per_1k_tokens": 5.0
        }
    },
    "anthropic": {
        "claude-3.5-sonnet": {
            "provider": "anthropic",
            "model_name": "claude-3.5-sonnet",
            "context_window": 200000,
            "supports_streaming": True,
            "cost_per_1k_tokens": 3.0
        }
    },
    "zhipu": {
        "glm-4.7": {
            "provider": "zhipu",
            "model_name": "glm-4.7",
            "context_window": 128000,
            "supports_streaming": True,
            "cost_per_1k_tokens": 0.5
        }
    },
    "ollama": {
        "qwen2.5-coder:14b": {
            "provider": "ollama",
            "model_name": "qwen2.5-coder:14b",
            "context_window": 32768,
            "supports_streaming": False,
            "cost_per_1k_tokens": 0.0
        },
        "qwen3.5-tools": {
            "provider": "ollama",
            "model_name": "qwen3.5-tools",
            "context_window": 32768,
            "supports_streaming": False,
            "cost_per_1k_tokens": 0.0
        }
    }
}


class MCPModelServer:
    """MCP Protocol implementation for model invocation."""

    def __init__(self, config_path: Optional[Path] = None):
        """
        Initialize the MCP Model Server.

        Args:
            config_path: Optional path to MCP configuration file
        """
        self.config_path = config_path or MCP_CONFIG_FILE
        self.config = self._load_config()
        self.provider_priority = self.config.get("provider_priority", [
            "ollama", "zhipu", "openai", "anthropic"
        ])

        # Initialize observability if available
        self.metrics_manager = MetricsManager() if OBSERVABILITY_AVAILABLE else None

    def _load_config(self) -> Dict[str, Any]:
        """Load MCP configuration from file."""
        if not self.config_path.exists():
            default_config = {
                "provider_priority": ["ollama", "zhipu", "openai", "anthropic"],
                "timeout_seconds": 60,
                "max_retries": 3
            }
            self._save_config(default_config)
            return default_config

        try:
            content = self.config_path.read_text()
            return json.loads(content)
        except Exception as e:
            logger.error(f"Failed to load MCP config: {e}")
            return {"provider_priority": ["ollama", "zhipu", "openai", "anthropic"]}

    def _save_config(self, config: Dict[str, Any]) -> None:
        """Save MCP configuration to file."""
        try:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            self.config_path.write_text(json.dumps(config, indent=2))
        except Exception as e:
            logger.error(f"Failed to save MCP config: {e}")

    def list_models(self, provider: Optional[str] = None) -> Dict[str, List[ModelInfo]]:
        """
        List available models, optionally filtered by provider.

        Args:
            provider: Optional provider name to filter

        Returns:
            Dict mapping provider names to lists of ModelInfo
        """
        if provider:
            if provider not in MODEL_REGISTRY:
                logger.warning(f"Unknown provider: {provider}")
                return {}
            return {provider: list(MODEL_REGISTRY[provider].values())}

        return {
            prov: list(models.values())
            for prov, models in MODEL_REGISTRY.items()
        }

    def get_model_info(self, provider: str, model: str) -> Optional[ModelInfo]:
        """
        Get detailed information about a specific model.

        Args:
            provider: Provider name
            model: Model name

        Returns:
            ModelInfo dict or None if not found
        """
        if provider not in MODEL_REGISTRY:
            return None

        return MODEL_REGISTRY[provider].get(model)

    def invoke_model(
        self,
        request: ModelInvocationRequest
    ) -> ModelInvocationResponse:
        """
        Invoke a model with the given request.

        Args:
            request: ModelInvocationRequest with provider, model, prompt, etc.

        Returns:
            ModelInvocationResponse with result or error
        """
        start_time = datetime.now(timezone.utc)

        try:
            provider = request.get("provider")
            model = request.get("model")
            prompt = request.get("prompt", "")

            if not provider or not model:
                return {
                    "success": False,
                    "output": None,
                    "input_tokens": None,
                    "output_tokens": None,
                    "error": "Missing provider or model",
                    "provider_used": "",
                    "model_used": "",
                    "latency_ms": 0.0
                }

            # Validate model exists
            model_info = self.get_model_info(provider, model)
            if not model_info:
                return {
                    "success": False,
                    "output": None,
                    "input_tokens": None,
                    "output_tokens": None,
                    "error": f"Model {model} not found for provider {provider}",
                    "provider_used": provider,
                    "model_used": model,
                    "latency_ms": 0.0
                }

            # Route to appropriate provider handler
            if provider == "ollama":
                output = self._invoke_ollama(model, prompt, request)
            elif provider == "openai":
                output = self._invoke_openai(model, prompt, request)
            elif provider == "anthropic":
                output = self._invoke_anthropic(model, prompt, request)
            elif provider == "zhipu":
                output = self._invoke_zhipu(model, prompt, request)
            else:
                return {
                    "success": False,
                    "output": None,
                    "input_tokens": None,
                    "output_tokens": None,
                    "error": f"Unsupported provider: {provider}",
                    "provider_used": provider,
                    "model_used": model,
                    "latency_ms": 0.0
                }

            latency = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000

            # Record observability metrics
            if self.metrics_manager:
                self.metrics_manager.record_invocation(
                    provider=provider,
                    model=model,
                    success=True,
                    latency_ms=latency,
                    input_tokens=len(prompt.split()),
                    output_tokens=len(output.split())
                )

            return {
                "success": True,
                "output": output,
                "input_tokens": len(prompt.split()),
                "output_tokens": len(output.split()),
                "error": None,
                "provider_used": provider,
                "model_used": model,
                "latency_ms": latency
            }

        except Exception as e:
            latency = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            logger.error(f"Model invocation failed: {e}")

            # Record failure metrics
            if self.metrics_manager:
                error_type = type(e).__name__
                self.metrics_manager.record_invocation(
                    provider=request.get("provider", ""),
                    model=request.get("model", ""),
                    success=False,
                    latency_ms=latency,
                    error_type=error_type
                )

            return {
                "success": False,
                "output": None,
                "input_tokens": None,
                "output_tokens": None,
                "error": str(e),
                "provider_used": request.get("provider", ""),
                "model_used": request.get("model", ""),
                "latency_ms": latency
            }

    def _invoke_ollama(
        self,
        model: str,
        prompt: str,
        request: ModelInvocationRequest
    ) -> str:
        """Invoke Ollama model."""
        try:
            # Use ollama CLI
            result = subprocess.run(
                ["ollama", "run", model, prompt],
                capture_output=True,
                text=True,
                timeout=self.config.get("timeout_seconds", 60)
            )

            if result.returncode != 0:
                raise RuntimeError(f"Ollama failed: {result.stderr}")

            return result.stdout.strip()

        except subprocess.TimeoutExpired:
            raise RuntimeError("Ollama request timed out")
        except FileNotFoundError:
            raise RuntimeError("Ollama CLI not found")

    def _invoke_openai(
        self,
        model: str,
        prompt: str,
        request: ModelInvocationRequest
    ) -> str:
        """Invoke OpenAI model (placeholder for actual implementation)."""
        # In production, this would use OpenAI Python SDK
        # For now, return a placeholder response
        logger.warning("OpenAI invocation not fully implemented - using placeholder")
        return f"[OpenAI {model} response placeholder for: {prompt[:50]}...]"

    def _invoke_anthropic(
        self,
        model: str,
        prompt: str,
        request: ModelInvocationRequest
    ) -> str:
        """Invoke Anthropic model (placeholder for actual implementation)."""
        # In production, this would use Anthropic Python SDK
        logger.warning("Anthropic invocation not fully implemented - using placeholder")
        return f"[Anthropic {model} response placeholder for: {prompt[:50]}...]"

    def _invoke_zhipu(
        self,
        model: str,
        prompt: str,
        request: ModelInvocationRequest
    ) -> str:
        """Invoke Zhipu model (placeholder for actual implementation)."""
        # In production, this would use Zhipu API
        logger.warning("Zhipu invocation not fully implemented - using placeholder")
        return f"[Zhipu {model} response placeholder for: {prompt[:50]}...]"

    def health_check(self, provider: str) -> bool:
        """
        Check if a provider is healthy and reachable.

        Args:
            provider: Provider name to check

        Returns:
            True if provider is healthy
        """
        try:
            if provider == "ollama":
                # Check if ollama is running
                result = subprocess.run(
                    ["ollama", "list"],
                    capture_output=True,
                    timeout=5
                )
                return result.returncode == 0

            # For other providers, we'd check API connectivity
            # For now, assume healthy
            return True

        except Exception as e:
            logger.error(f"Health check failed for {provider}: {e}")
            return False

    def get_provider_status(self) -> Dict[str, Dict[str, Any]]:
        """
        Get health status of all providers.

        Returns:
            Dict with provider status information
        """
        status = {}

        for provider in MODEL_REGISTRY.keys():
            status[provider] = {
                "healthy": self.health_check(provider),
                "models_count": len(MODEL_REGISTRY[provider]),
                "models": list(MODEL_REGISTRY[provider].keys())
            }

        return status


def main():
    """CLI interface for MCP Model Server."""
    import argparse

    parser = argparse.ArgumentParser(description="MCP Model Server CLI")
    subparsers = parser.add_subparsers(dest='command', help='Available commands')

    # list-models command
    list_parser = subparsers.add_parser('list-models', help='List available models')
    list_parser.add_argument('--provider', help='Filter by provider')

    # get-model-info command
    info_parser = subparsers.add_parser('get-model-info', help='Get model information')
    info_parser.add_argument('provider', help='Provider name')
    info_parser.add_argument('model', help='Model name')

    # invoke-model command
    invoke_parser = subparsers.add_parser('invoke-model', help='Invoke a model')
    invoke_parser.add_argument('provider', help='Provider name')
    invoke_parser.add_argument('model', help='Model name')
    invoke_parser.add_argument('prompt', help='Prompt text')
    invoke_parser.add_argument('--max-tokens', type=int, default=1000)
    invoke_parser.add_argument('--temperature', type=float, default=0.7)

    # health-check command
    health_parser = subparsers.add_parser('health-check', help='Check provider health')
    health_parser.add_argument('provider', help='Provider name')

    # provider-status command
    status_parser = subparsers.add_parser('provider-status', help='Get all provider status')

    args = parser.parse_args()

    server = MCPModelServer()

    if args.command == 'list-models':
        models = server.list_models(args.provider)
        print(json.dumps(models, indent=2))

    elif args.command == 'get-model-info':
        info = server.get_model_info(args.provider, args.model)
        if info:
            print(json.dumps(info, indent=2))
        else:
            print(f"Model {args.model} not found for provider {args.provider}")

    elif args.command == 'invoke-model':
        request = {
            "provider": args.provider,
            "model": args.model,
            "prompt": args.prompt,
            "max_tokens": args.max_tokens,
            "temperature": args.temperature
        }
        response = server.invoke_model(request)

        if response["success"]:
            print(f"Output: {response['output']}")
            print(f"\nTokens: {response['input_tokens']} in, {response['output_tokens']} out")
            print(f"Latency: {response['latency_ms']:.1f}ms")
        else:
            print(f"Error: {response['error']}")

    elif args.command == 'health-check':
        healthy = server.health_check(args.provider)
        print(f"{args.provider}: {'HEALTHY' if healthy else 'UNHEALTHY'}")

    elif args.command == 'provider-status':
        status = server.get_provider_status()
        print(json.dumps(status, indent=2))

    else:
        parser.print_help()


if __name__ == "__main__":
    main()