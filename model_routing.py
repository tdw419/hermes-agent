#!/usr/bin/env python3
"""
Model Routing Layer - Select optimal models based on task type and complexity.
Supports orchestrator/executor tiers, cost efficiency, and failover capability.
"""

import os
import argparse
import json
import re
import logging
from pathlib import Path
from typing import Dict, Optional, List
from dataclasses import dataclass, asdict

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class ModelConfig:
    """Model configuration for routing."""
    model: str  # e.g., "anthropic/claude-3.5-sonnet", "zhipu/glm-4.7"
    provider: str  # e.g., "anthropic", "zhipu", "openai", "ollama"
    tasks: List[str]  # Task types this model handles
    cost_threshold: float  # Max cost per 1K tokens (USD)
    context_window: int  # Max context tokens
    priority: int  # Routing priority (lower = higher)
    mcp_config: Optional[Dict] = None  # MCP server configuration
    fallback_providers: Optional[List[str]] = None  # Fallback provider chain


# Default model tiers configuration
DEFAULT_TIERS = {
    "orchestrator": ModelConfig(
        model="anthropic/claude-3.5-sonnet",
        provider="anthropic",
        tasks=["planning", "architecture", "code_review"],
        cost_threshold=0.10,
        context_window=200000,
        priority=1
    ),
    "executor": ModelConfig(
        model="zhipu/glm-4.7",
        provider="zhipu",
        tasks=["code_generation", "bug_fix", "test_writing"],
        cost_threshold=0.02,
        context_window=128000,
        priority=2
    ),
    "fallback": ModelConfig(
        model="openai/gpt-4o-mini",
        provider="openai",
        tasks=["*"],  # Wildcard - handles any task
        cost_threshold=0.01,
        context_window=128000,
        priority=3
    )
}


# Task type taxonomy
TASK_TYPES = {
    "planning": {
        "description": "Creating PRDs, roadmaps, project plans",
        "keywords": ["plan", "roadmap", "prd", "spec", "architecture", "design"]
    },
    "architecture": {
        "description": "System design, component interfaces",
        "keywords": ["architecture", "design", "interface", "component", "system"]
    },
    "code_review": {
        "description": "Review, security audit, refactoring",
        "keywords": ["review", "audit", "refactor", "cleanup", "optimize"]
    },
    "code_generation": {
        "description": "Implementation, feature add",
        "keywords": ["implement", "create", "build", "feature", "add"]
    },
    "bug_fix": {
        "description": "Debug, error resolution",
        "keywords": ["fix", "debug", "error", "bug", "issue"]
    },
    "test_writing": {
        "description": "Test suite creation",
        "keywords": ["test", "pytest", "unit test", "integration test"]
    },
    "refactoring": {
        "description": "Code cleanup, optimization",
        "keywords": ["refactor", "cleanup", "optimize", "improve"]
    }
}


def load_config(config_path: str = None) -> Dict:
    """
    Load model routing configuration from file or use defaults.
    
    Args:
        config_path: Path to config file (JSON or YAML)
    
    Returns:
        Dict with 'tiers' and 'fallback' keys
    """
    if config_path and Path(config_path).exists():
        try:
            if config_path.endswith('.json'):
                with open(config_path, 'r') as f:
                    return json.load(f)
            elif config_path.endswith(('.yaml', '.yml')):
                # Simple YAML parsing for our format
                import yaml
                with open(config_path, 'r') as f:
                    return yaml.safe_load(f)
        except Exception as e:
            print(f"Warning: Failed to load config from {config_path}: {e}")
            print("Using default configuration")
    
    return {
        "tiers": {k: asdict(v) for k, v in DEFAULT_TIERS.items()},
        "fallback": asdict(DEFAULT_TIERS["fallback"])
    }


def classify_task(description: str, task_type: str = None) -> str:
    """
    Classify a task by type based on description or explicit type.
    
    Args:
        description: Task description text
        task_type: Explicit task type (overrides detection)
    
    Returns:
        Task type string
    """
    if task_type:
        return task_type
    
    description_lower = description.lower()
    
    for task_type, metadata in TASK_TYPES.items():
        for keyword in metadata["keywords"]:
            if keyword in description_lower:
                return task_type
    
    # Default to code_generation if no match
    return "code_generation"


def estimate_complexity(description: str) -> int:
    """
    Estimate task complexity (1-10 scale).
    
    Factors:
    - Length of description (longer = more complex)
    - Number of unique keywords
    - Presence of complexity indicators
    
    Args:
        description: Task description
    
    Returns:
        Complexity score (1-10)
    """
    score = 1
    
    # Length factor
    length_factor = min(len(description) / 200, 5)
    score += length_factor
    
    # Complexity indicators
    complexity_indicators = [
        "multiple", "integrate", "system", "complex", "architecture",
        "performance", "security", "scalable", "distributed", "async"
    ]
    for indicator in complexity_indicators:
        if indicator in description.lower():
            score += 1
    
    return min(int(score), 10)


def route_task(
    description: str,
    task_type: str = None,
    complexity: int = None,
    cost_budget: float = None,
    config_path: str = None,
    manual_override: str = None
) -> Dict:
    """
    Route a task to the optimal model.
    
    Args:
        description: Task description
        task_type: Explicit task type (optional, auto-detected if not provided)
        complexity: Complexity score (1-10, auto-estimated if not provided)
        cost_budget: Max cost per 1K tokens (optional)
        config_path: Path to config file (optional)
        manual_override: Force specific model (overrides routing)
    
    Returns:
        Dict with model config and routing decision
    """
    # Load configuration
    config = load_config(config_path)
    tiers = config.get("tiers", {})
    fallback = config.get("fallback")
    
    # Manual override
    if manual_override:
        return {
            "model": manual_override,
            "provider": "manual",
            "reason": "manual_override",
            "task_type": task_type or "unknown",
            "complexity": complexity or 0,
            "cost": "override"
        }
    
    # Classify task
    classified_type = classify_task(description, task_type)
    
    # Estimate complexity if not provided
    estimated_complexity = complexity if complexity else estimate_complexity(description)
    
    # Find best model
    best_model = None
    best_priority = float('inf')
    
    for tier_name, tier_config in tiers.items():
        tier_data = tier_config if isinstance(tier_config, dict) else asdict(tier_config)
        
        # Check if model handles this task type
        model_tasks = tier_data.get("tasks", [])
        if classified_type not in model_tasks and "*" not in model_tasks:
            continue
        
        # Check cost budget
        model_cost = tier_data.get("cost_threshold", float('inf'))
        if cost_budget and model_cost > cost_budget:
            continue
        
        # Check context window requirement (complexity * 2K tokens)
        required_context = estimated_complexity * 2000
        model_context = tier_data.get("context_window", 0)
        if model_context < required_context:
            continue
        
        # Select best by priority
        model_priority = tier_data.get("priority", 999)
        if model_priority < best_priority:
            best_model = tier_data
            best_priority = model_priority
    
    # Fallback if no model found
    if not best_model and fallback:
        best_model = fallback if isinstance(fallback, dict) else asdict(fallback)
    
    if not best_model:
        # Last resort: default to fallback model
        return {
            "model": "openai/gpt-4o-mini",
            "provider": "openai",
            "reason": "last_resort_fallback",
            "task_type": classified_type,
            "complexity": estimated_complexity,
            "cost": "unknown"
        }
    
    return {
        "model": best_model.get("model"),
        "provider": best_model.get("provider"),
        "reason": f"matched_task_type_{classified_type}",
        "task_type": classified_type,
        "complexity": estimated_complexity,
        "cost": best_model.get("cost_threshold"),
        "priority": best_priority
    }


def get_model_info(model: str, config_path: str = None) -> Optional[Dict]:
    """
    Get information about a specific model.
    
    Args:
        model: Model identifier (e.g., "anthropic/claude-3.5-sonnet")
        config_path: Path to config file (optional)
    
    Returns:
        Model info dict or None if not found
    """
    config = load_config(config_path)
    tiers = config.get("tiers", {})
    
    for tier_name, tier_config in tiers.items():
        tier_data = tier_config if isinstance(tier_config, dict) else asdict(tier_config)
        if tier_data.get("model") == model:
            return {
                "model": tier_data.get("model"),
                "provider": tier_data.get("provider"),
                "tasks": tier_data.get("tasks"),
                "cost_threshold": tier_data.get("cost_threshold"),
                "context_window": tier_data.get("context_window"),
                "priority": tier_data.get("priority"),
                "tier": tier_name
            }
    
    return None


def list_models(config_path: str = None) -> List[Dict]:
    """
    List all available models from configuration.
    
    Args:
        config_path: Path to config file (optional)
    
    Returns:
        List of model info dicts
    """
    config = load_config(config_path)
    tiers = config.get("tiers", {})
    
    models = []
    for tier_name, tier_config in tiers.items():
        tier_data = tier_config if isinstance(tier_config, dict) else asdict(tier_config)
        models.append({
            "model": tier_data.get("model"),
            "provider": tier_data.get("provider"),
            "tasks": tier_data.get("tasks"),
            "cost_threshold": tier_data.get("cost_threshold"),
            "context_window": tier_data.get("context_window"),
            "priority": tier_data.get("priority"),
            "tier": tier_name,
            "mcp_config": tier_data.get("mcp_config"),
            "fallback_providers": tier_data.get("fallback_providers")
        })
    
    return sorted(models, key=lambda x: x["priority"])


# MCP Integration Functions

def has_mcp_config() -> bool:
    """Check if MCP components are available."""
    try:
        from mcp_model_server import MCPModelServer
        from provider_failover import ProviderFailover
        return True
    except ImportError:
        return False


def mcp_route_task(
    description: str,
    task_type: Optional[str] = None,
    complexity: Optional[int] = None,
    cost_budget: Optional[float] = None,
    max_attempts: int = 3
) -> Dict:
    """
    Route task using MCP server for provider selection and failover.
    
    Args:
        description: Task description
        task_type: Explicit task type (optional, auto-detected if not provided)
        complexity: Complexity score (1-10, auto-estimated if not provided)
        cost_budget: Max cost per 1K tokens (optional)
        max_attempts: Maximum failover attempts
    
    Returns:
        Dict with model config and routing decision
    """
    if not has_mcp_config():
        raise RuntimeError("MCP components not available. Install mcp_model_server and provider_failover.")
    
    from mcp_model_server import MCPModelServer
    from provider_failover import ProviderFailover
    
    # Classify task
    classified_type = classify_task(description, task_type)
    
    # Estimate complexity if not provided
    estimated_complexity = complexity if complexity else estimate_complexity(description)
    
    # Initialize MCP components
    mcp_server = MCPModelServer()
    failover = ProviderFailover()
    
    # Get optimal model from routing config
    routing_config = load_config().get("tiers", {})
    
    # Find best model based on task type
    best_model = None
    for tier_name, tier_config in routing_config.items():
        tier_data = tier_config if isinstance(tier_config, dict) else asdict(tier_config)
        
        # Check if model handles this task type
        model_tasks = tier_data.get("tasks", [])
        if classified_type not in model_tasks and "*" not in model_tasks:
            continue
        
        # Check cost budget
        model_cost = tier_data.get("cost_threshold", float('inf'))
        if cost_budget and model_cost > cost_budget:
            continue
        
        # Check context window requirement
        required_context = estimated_complexity * 2000
        model_context = tier_data.get("context_window", 0)
        if model_context < required_context:
            continue
        
        best_model = tier_data
        break
    
    if not best_model:
        raise RuntimeError(f"No suitable model found for task type: {classified_type}")
    
    provider = best_model.get("provider")
    model = best_model.get("model")
    fallback_providers = best_model.get("fallback_providers", [])
    
    # Use failover for provider selection
    def invoke_func(selected_provider: str, selected_model: str, request: Dict) -> Dict:
        response = mcp_server.invoke_model({
            "provider": selected_provider,
            "model": selected_model,
            "prompt": description,
            "max_tokens": request.get("max_tokens"),
            "temperature": request.get("temperature")
        })
        
        if not response["success"]:
            raise RuntimeError(response.get("error", "Unknown error"))
        
        return response
    
    try:
        result = failover.invoke_with_failover(
            provider,
            model,
            invoke_func,
            {"description": description, "task_type": classified_type}
        )
        
        return {
            "model": result.get("model_used", model),
            "provider": result.get("provider_used", provider),
            "reason": f"mcp_routed_{classified_type}",
            "task_type": classified_type,
            "complexity": estimated_complexity,
            "cost": best_model.get("cost_threshold"),
            "priority": best_model.get("priority"),
            "mcp_enabled": True,
            "output": result.get("output"),
            "latency_ms": result.get("latency_ms"),
            "tokens": {
                "input": result.get("input_tokens"),
                "output": result.get("output_tokens")
            }
        }
    
    except Exception as e:
        raise RuntimeError(f"MCP routing failed: {e}")


def route_task_with_mcp(
    description: str,
    task_type: str = None,
    complexity: int = None,
    cost_budget: float = None,
    config_path: str = None,
    manual_override: str = None,
    use_mcp: bool = True
) -> Dict:
    """
    Route task with optional MCP integration.
    
    Args:
        description: Task description
        task_type: Explicit task type (optional, auto-detected if not provided)
        complexity: Complexity score (1-10, auto-estimated if not provided)
        cost_budget: Max cost per 1K tokens (optional)
        config_path: Path to config file (optional)
        manual_override: Force specific model (overrides routing)
        use_mcp: Whether to use MCP integration if available
    
    Returns:
        Dict with model config and routing decision
    """
    # Manual override takes precedence
    if manual_override:
        return {
            "model": manual_override,
            "provider": "manual",
            "reason": "manual_override",
            "task_type": task_type or "unknown",
            "complexity": complexity or 0,
            "cost": "override",
            "mcp_enabled": False
        }
    
    # Try MCP routing first if enabled and available
    if use_mcp and has_mcp_config():
        try:
            return mcp_route_task(
                description=description,
                task_type=task_type or None,
                complexity=complexity or None,
                cost_budget=cost_budget or None
            )
        except Exception as e:
            logger.warning(f"MCP routing failed, falling back to standard routing: {e}")
    
    # Fallback to standard routing
    return route_task(
        description=description,
        task_type=task_type,
        complexity=complexity,
        cost_budget=cost_budget,
        config_path=config_path
    )


def main():
    parser = argparse.ArgumentParser(description="Model Routing Layer")
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    # route command
    route_parser = subparsers.add_parser('route', help='Route task to optimal model')
    route_parser.add_argument('description', help='Task description')
    route_parser.add_argument('--type', help='Task type (planning, architecture, code_review, code_generation, bug_fix, test_writing, refactoring)')
    route_parser.add_argument('--complexity', type=int, help='Complexity score (1-10)')
    route_parser.add_argument('--budget', type=float, help='Cost budget per 1K tokens')
    route_parser.add_argument('--config', help='Path to config file')
    route_parser.add_argument('--override', help='Manual model override')
    route_parser.add_argument('--json', action='store_true', help='Output as JSON')
    
    # classify command
    classify_parser = subparsers.add_parser('classify', help='Classify task type')
    classify_parser.add_argument('description', help='Task description')
    classify_parser.add_argument('--json', action='store_true', help='Output as JSON')
    
    # complexity command
    complexity_parser = subparsers.add_parser('complexity', help='Estimate task complexity')
    complexity_parser.add_argument('description', help='Task description')
    complexity_parser.add_argument('--json', action='store_true', help='Output as JSON')
    
    # list command
    list_parser = subparsers.add_parser('list', help='List available models')
    list_parser.add_argument('--config', help='Path to config file')
    list_parser.add_argument('--json', action='store_true', help='Output as JSON')
    
    # info command
    info_parser = subparsers.add_parser('info', help='Get model information')
    info_parser.add_argument('model', help='Model identifier')
    info_parser.add_argument('--config', help='Path to config file')
    info_parser.add_argument('--json', action='store_true', help='Output as JSON')
    
    args = parser.parse_args()
    
    if args.command == 'route':
        result = route_task(
            description=args.description,
            task_type=args.type,
            complexity=args.complexity,
            cost_budget=args.budget,
            config_path=args.config,
            manual_override=args.override
        )
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(f"Model: {result['model']}")
            print(f"Provider: {result['provider']}")
            print(f"Reason: {result['reason']}")
            print(f"Task type: {result['task_type']}")
            print(f"Complexity: {result['complexity']}/10")
            print(f"Cost: ${result['cost']}/1K tokens")
    
    elif args.command == 'classify':
        task_type = classify_task(args.description)
        if args.json:
            print(json.dumps({"task_type": task_type}, indent=2))
        else:
            print(task_type)
    
    elif args.command == 'complexity':
        complexity = estimate_complexity(args.description)
        if args.json:
            print(json.dumps({"complexity": complexity}, indent=2))
        else:
            print(f"Complexity: {complexity}/10")
    
    elif args.command == 'list':
        models = list_models(args.config)
        if args.json:
            print(json.dumps(models, indent=2))
        else:
            print(f"Available models ({len(models)}):")
            for model in models:
                print(f"  - [{model['tier']}] {model['model']} (priority {model['priority']}, ${model['cost_threshold']}/1K)")
    
    elif args.command == 'info':
        info = get_model_info(args.model, args.config)
        if args.json:
            print(json.dumps(info, indent=2))
        else:
            if info:
                print(f"Model: {info['model']}")
                print(f"Provider: {info['provider']}")
                print(f"Tier: {info['tier']}")
                print(f"Tasks: {', '.join(info['tasks'])}")
                print(f"Cost: ${info['cost_threshold']}/1K tokens")
                print(f"Context: {info['context_window']} tokens")
                print(f"Priority: {info['priority']}")
            else:
                print(f"Model not found: {args.model}")
                exit(1)
    
    else:
        parser.print_help()


if __name__ == "__main__":
    main()