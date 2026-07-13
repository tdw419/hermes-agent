#!/usr/bin/env python3
"""
Unified Context Layer - Standardize context format across all providers.
Part of Eager Hermes Architecture Phase 6: Model-Agnostic MCP Integration.
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, TypedDict, Union

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Constants
STATE_DIR = Path.home() / ".hermes" / "eager-state"
CONTEXT_CONFIG_FILE = STATE_DIR / "context_config.json"


# Unified context format (provider-agnostic)
class UnifiedContext(TypedDict):
    """Standardized context format for all providers."""
    messages: List[Dict[str, str]]
    system_prompt: Optional[str]
    metadata: Dict[str, Any]
    provider_hints: Dict[str, Any]


# Provider-specific context formats
class OpenAIContext(TypedDict):
    """OpenAI API context format."""
    messages: List[Dict[str, str]]
    model: str
    temperature: Optional[float]
    max_tokens: Optional[int]
    stream: Optional[bool]


class AnthropicContext(TypedDict):
    """Anthropic API context format."""
    messages: List[Dict[str, str]]
    system: Optional[str]
    model: str
    max_tokens: int
    temperature: Optional[float]


class ZhipuContext(TypedDict):
    """Zhipu API context format."""
    messages: List[Dict[str, str]]
    model: str
    temperature: Optional[float]
    max_tokens: Optional[int]


class OllamaContext(TypedDict):
    """Ollama context format (simple prompt)."""
    prompt: str
    model: str
    options: Optional[Dict[str, Any]]


class UnifiedContextLayer:
    """Standardizes context format across all providers."""

    def __init__(self, config_path: Optional[Path] = None):
        """
        Initialize the Unified Context Layer.

        Args:
            config_path: Optional path to configuration file
        """
        self.config_path = config_path or CONTEXT_CONFIG_FILE
        self.config = self._load_config()
        self.provider_transformers = {
            "openai": self._to_openai,
            "anthropic": self._to_anthropic,
            "zhipu": self._to_zhipu,
            "ollama": self._to_ollama
        }

    def _load_config(self) -> Dict[str, Any]:
        """Load configuration from file."""
        default_config = {
            "default_temperature": 0.7,
            "default_max_tokens": 1000,
            "provider_defaults": {
                "openai": {
                    "model": "gpt-4o-mini",
                    "temperature": 0.7,
                    "max_tokens": 1000
                },
                "anthropic": {
                    "model": "claude-3.5-sonnet",
                    "temperature": 0.7,
                    "max_tokens": 1000
                },
                "zhipu": {
                    "model": "glm-4.7",
                    "temperature": 0.7,
                    "max_tokens": 1000
                },
                "ollama": {
                    "model": "qwen2.5-coder:14b",
                    "temperature": 0.7
                }
            }
        }

        if not self.config_path.exists():
            self._save_config(default_config)
            return default_config

        try:
            content = self.config_path.read_text()
            return json.loads(content)
        except Exception as e:
            logger.error(f"Failed to load context config: {e}")
            return default_config

    def _save_config(self, config: Dict[str, Any]) -> None:
        """Save configuration to file."""
        try:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            self.config_path.write_text(json.dumps(config, indent=2))
        except Exception as e:
            logger.error(f"Failed to save context config: {e}")

    def standardize_context(
        self,
        provider_context: Union[Dict, str],
        source_provider: str
    ) -> UnifiedContext:
        """
        Convert provider-specific context to unified format.

        Args:
            provider_context: Provider-specific context (dict or string)
            source_provider: Name of the source provider

        Returns:
            UnifiedContext in standardized format

        Raises:
            ValueError: If provider_context is invalid or unsupported
        """
        try:
            if source_provider not in self.provider_transformers:
                raise ValueError(f"Unsupported provider: {source_provider}")

            # Convert to unified format
            if isinstance(provider_context, str):
                # Simple prompt string
                unified = self._string_to_unified(provider_context)
            elif isinstance(provider_context, dict):
                # Provider-specific format
                unified = self._provider_to_unified(provider_context, source_provider)
            else:
                raise ValueError(f"Invalid context type: {type(provider_context)}")

            logger.info(f"Standardized context from {source_provider}")
            return unified

        except Exception as e:
            logger.error(f"Failed to standardize context: {e}")
            raise ValueError(f"Context standardization failed: {e}")

    def _string_to_unified(self, prompt: str) -> UnifiedContext:
        """Convert simple string prompt to unified format."""
        return {
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "system_prompt": None,
            "metadata": {
                "source_type": "string",
                "message_count": 1
            },
            "provider_hints": {}
        }

    def _provider_to_unified(
        self,
        provider_context: Dict,
        provider: str
    ) -> UnifiedContext:
        """Convert provider-specific format to unified format."""
        if provider == "openai":
            return self._openai_to_unified(provider_context)  # type: ignore
        elif provider == "anthropic":
            return self._anthropic_to_unified(provider_context)  # type: ignore
        elif provider == "zhipu":
            return self._zhipu_to_unified(provider_context)  # type: ignore
        elif provider == "ollama":
            return self._ollama_to_unified(provider_context)  # type: ignore
        else:
            raise ValueError(f"Unknown provider: {provider}")

    def _openai_to_unified(self, context: OpenAIContext) -> UnifiedContext:
        """Convert OpenAI format to unified."""
        return {
            "messages": context.get("messages", []),
            "system_prompt": None,  # OpenAI doesn't separate system prompt
            "metadata": {
                "source_provider": "openai",
                "model": context.get("model"),
                "temperature": context.get("temperature"),
                "max_tokens": context.get("max_tokens"),
                "stream": context.get("stream", False)
            },
            "provider_hints": {
                "openai": {
                    "stream": context.get("stream", False)
                }
            }
        }

    def _anthropic_to_unified(self, context: AnthropicContext) -> UnifiedContext:
        """Convert Anthropic format to unified."""
        messages = context.get("messages", [])

        # Extract system prompt if present
        system_prompt = context.get("system")

        return {
            "messages": messages,
            "system_prompt": system_prompt,
            "metadata": {
                "source_provider": "anthropic",
                "model": context.get("model"),
                "temperature": context.get("temperature"),
                "max_tokens": context.get("max_tokens")
            },
            "provider_hints": {
                "anthropic": {
                    "has_system_prompt": system_prompt is not None
                }
            }
        }

    def _zhipu_to_unified(self, context: ZhipuContext) -> UnifiedContext:
        """Convert Zhipu format to unified."""
        return {
            "messages": context.get("messages", []),
            "system_prompt": None,
            "metadata": {
                "source_provider": "zhipu",
                "model": context.get("model"),
                "temperature": context.get("temperature"),
                "max_tokens": context.get("max_tokens")
            },
            "provider_hints": {}
        }

    def _ollama_to_unified(self, context: OllamaContext) -> UnifiedContext:
        """Convert Ollama format to unified."""
        prompt = context.get("prompt", "")

        return {
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "system_prompt": None,
            "metadata": {
                "source_provider": "ollama",
                "model": context.get("model"),
                "options": context.get("options")
            },
            "provider_hints": {
                "ollama": {
                    "options": context.get("options")
                }
            }
        }

    def transform_to_provider(
        self,
        unified_context: UnifiedContext,
        target_provider: str,
        model_override: Optional[str] = None
    ) -> Union[OpenAIContext, AnthropicContext, ZhipuContext, OllamaContext]:
        """
        Transform unified context to provider-specific format.

        Args:
            unified_context: Unified context format
            target_provider: Target provider name
            model_override: Optional model name override

        Returns:
            Provider-specific context format

        Raises:
            ValueError: If target_provider is unsupported
        """
        if target_provider not in self.provider_transformers:
            raise ValueError(f"Unsupported target provider: {target_provider}")

        transformer = self.provider_transformers[target_provider]
        return transformer(unified_context, model_override)

    def _to_openai(
        self,
        unified: UnifiedContext,
        model_override: Optional[str] = None
    ) -> OpenAIContext:
        """Transform to OpenAI format."""
        metadata = unified.get("metadata", {})

        return {
            "messages": unified.get("messages", []),
            "model": model_override or metadata.get("model") or self.config["provider_defaults"]["openai"]["model"],
            "temperature": metadata.get("temperature", self.config["default_temperature"]),
            "max_tokens": metadata.get("max_tokens", self.config["default_max_tokens"]),
            "stream": unified.get("provider_hints", {}).get("openai", {}).get("stream", False)
        }

    def _to_anthropic(
        self,
        unified: UnifiedContext,
        model_override: Optional[str] = None
    ) -> AnthropicContext:
        """Transform to Anthropic format."""
        metadata = unified.get("metadata", {})

        return {
            "messages": unified.get("messages", []),
            "system": unified.get("system_prompt"),
            "model": model_override or metadata.get("model") or self.config["provider_defaults"]["anthropic"]["model"],
            "max_tokens": metadata.get("max_tokens", self.config["default_max_tokens"]),
            "temperature": metadata.get("temperature", self.config["default_temperature"])
        }

    def _to_zhipu(
        self,
        unified: UnifiedContext,
        model_override: Optional[str] = None
    ) -> ZhipuContext:
        """Transform to Zhipu format."""
        metadata = unified.get("metadata", {})

        return {
            "messages": unified.get("messages", []),
            "model": model_override or metadata.get("model") or self.config["provider_defaults"]["zhipu"]["model"],
            "temperature": metadata.get("temperature", self.config["default_temperature"]),
            "max_tokens": metadata.get("max_tokens", self.config["default_max_tokens"])
        }

    def _to_ollama(
        self,
        unified: UnifiedContext,
        model_override: Optional[str] = None
    ) -> OllamaContext:
        """Transform to Ollama format."""
        metadata = unified.get("metadata", {})

        # Combine messages into single prompt
        messages = unified.get("messages", [])
        prompt_parts = []

        # Add system prompt if present
        if unified.get("system_prompt"):
            prompt_parts.append(f"System: {unified['system_prompt']}")

        # Add messages
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            prompt_parts.append(f"{role.capitalize()}: {content}")

        prompt = "\n\n".join(prompt_parts)

        return {
            "prompt": prompt,
            "model": model_override or metadata.get("model") or self.config["provider_defaults"]["ollama"]["model"],
            "options": unified.get("provider_hints", {}).get("ollama", {}).get("options")
        }

    def get_supported_providers(self) -> List[str]:
        """Get list of supported providers."""
        return list(self.provider_transformers.keys())

    def validate_context(
        self,
        context: UnifiedContext,
        target_provider: str
    ) -> Dict[str, Any]:
        """
        Validate that a unified context is compatible with a target provider.

        Args:
            context: Unified context to validate
            target_provider: Target provider to validate against

        Returns:
            Dict with validation results
        """
        issues = []
        warnings = []

        # Check required fields
        if "messages" not in context:
            issues.append("Missing 'messages' field")

        if not isinstance(context.get("messages"), list):
            issues.append("'messages' must be a list")

        # Check message format
        messages = context.get("messages", [])
        for i, msg in enumerate(messages):
            if not isinstance(msg, dict):
                issues.append(f"Message {i} is not a dict")
                continue

            if "role" not in msg:
                issues.append(f"Message {i} missing 'role'")

            if "content" not in msg:
                issues.append(f"Message {i} missing 'content'")

        # Provider-specific validation
        if target_provider == "anthropic":
            # Anthropic requires max_tokens
            metadata = context.get("metadata", {})
            if not metadata.get("max_tokens"):
                warnings.append("Anthropic recommends setting max_tokens")

        elif target_provider == "ollama":
            # Ollama works with simple prompts
            if len(messages) == 1 and messages[0].get("role") == "user":
                # Optimal for Ollama
                pass
            else:
                warnings.append("Ollama works best with single user message")

        return {
            "valid": len(issues) == 0,
            "issues": issues,
            "warnings": warnings,
            "provider": target_provider
        }


def main():
    """CLI interface for Unified Context Layer."""
    import argparse

    parser = argparse.ArgumentParser(description="Unified Context Layer CLI")
    subparsers = parser.add_subparsers(dest='command', help='Available commands')

    # standardize command
    std_parser = subparsers.add_parser('standardize', help='Standardize provider context')
    std_parser.add_argument('provider', help='Source provider (openai, anthropic, zhipu, ollama)')
    std_parser.add_argument('context_json', help='Provider-specific context as JSON string')

    # transform command
    transform_parser = subparsers.add_parser('transform', help='Transform to provider format')
    transform_parser.add_argument('target_provider', help='Target provider')
    transform_parser.add_argument('unified_json', help='Unified context as JSON string')
    transform_parser.add_argument('--model', help='Model override')

    # validate command
    validate_parser = subparsers.add_parser('validate', help='Validate context for provider')
    validate_parser.add_argument('provider', help='Target provider')
    validate_parser.add_argument('unified_json', help='Unified context as JSON string')

    # list-providers command
    list_parser = subparsers.add_parser('list-providers', help='List supported providers')

    args = parser.parse_args()

    layer = UnifiedContextLayer()

    if args.command == 'standardize':
        try:
            provider_context = json.loads(args.context_json)
            unified = layer.standardize_context(provider_context, args.provider)
            print(json.dumps(unified, indent=2))
        except Exception as e:
            print(f"Error: {e}")

    elif args.command == 'transform':
        try:
            unified = json.loads(args.unified_json)
            provider_context = layer.transform_to_provider(unified, args.target_provider, args.model)
            print(json.dumps(provider_context, indent=2))
        except Exception as e:
            print(f"Error: {e}")

    elif args.command == 'validate':
        try:
            unified = json.loads(args.unified_json)
            result = layer.validate_context(unified, args.provider)
            print(json.dumps(result, indent=2))
        except Exception as e:
            print(f"Error: {e}")

    elif args.command == 'list-providers':
        providers = layer.get_supported_providers()
        print("Supported providers:")
        for provider in providers:
            print(f"  - {provider}")

    else:
        parser.print_help()


if __name__ == "__main__":
    main()