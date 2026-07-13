#!/usr/bin/env python3
"""
Test Discovery Skill - Auto-detect test commands from codebase.
Supports: pytest, npm test, cargo test, go test, make test.
"""

import os
import re
import argparse
import json
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple


def detect_pytest(project_dir: str = ".") -> Optional[str]:
    """
    Detect pytest configuration and return appropriate test command.
    
    Returns:
        Test command string or None if pytest not found
    """
    project_path = Path(project_dir).expanduser().absolute()
    
    # Check for pytest.ini or pyproject.toml with pytest config
    pytest_ini = project_path / "pytest.ini"
    pyproject_toml = project_path / "pyproject.toml"
    setup_cfg = project_path / "setup.cfg"
    tox_ini = project_path / "tox.ini"
    
    # Check for test directories
    test_dirs = [
        project_path / "tests",
        project_path / "test",
    ]
    
    # Check for pytest marker in pyproject.toml
    if pyproject_toml.exists():
        content = pyproject_toml.read_text()
        if "pytest" in content or "tool.pytest" in content:
            # Has pytest config
            if test_dirs[0].exists():
                return "pytest tests/ -v"
            elif test_dirs[1].exists():
                return "pytest test/ -v"
            return "pytest -v"
    
    # Check pytest.ini
    if pytest_ini.exists():
        return "pytest -v"
    
    # Check setup.cfg for pytest section
    if setup_cfg.exists():
        content = setup_cfg.read_text()
        if "[tool:pytest]" in content or "[pytest]" in content:
            return "pytest -v"
    
    # Check for tests/ directory or test_*.py files
    if test_dirs[0].exists() or test_dirs[1].exists():
        return "pytest -v"
    
    # Check for test_*.py files in root
    for pattern in ["test_*.py", "*_test.py"]:
        if list(project_path.glob(pattern)):
            return "pytest -v"
    
    return None


def detect_npm_test(project_dir: str = ".") -> Optional[str]:
    """
    Detect Node.js/npm project and return test command.
    
    Returns:
        Test command string or None if not npm project
    """
    project_path = Path(project_dir).expanduser().absolute()
    
    # Check for package.json
    package_json = project_path / "package.json"
    if not package_json.exists():
        return None
    
    content = package_json.read_text()
    
    # Check for test script
    if '"test"' in content or "'test'" in content:
        return "npm test"
    
    # Check for test-related scripts
    test_scripts = []
    for script_name in ["test", "test:unit", "test:integration", "test:watch"]:
        if f'"{script_name}"' in content or f"'{script_name}'" in content:
            test_scripts.append(f"npm run {script_name}")
    
    if test_scripts:
        return test_scripts[0]  # Return first found
    
    return None


def detect_cargo_test(project_dir: str = ".") -> Optional[str]:
    """
    Detect Rust/Cargo project and return test command.
    
    Returns:
        Test command string or None if not cargo project
    """
    project_path = Path(project_dir).expanduser().absolute()
    
    # Check for Cargo.toml
    cargo_toml = project_path / "Cargo.toml"
    if not cargo_toml.exists():
        return None
    
    return "cargo test --verbose"


def detect_go_test(project_dir: str = ".") -> Optional[str]:
    """
    Detect Go project and return test command.
    
    Returns:
        Test command string or None if not Go project
    """
    project_path = Path(project_dir).expanduser().absolute()
    
    # Check for go.mod
    go_mod = project_path / "go.mod"
    if not go_mod.exists():
        # Also check for *.go files
        if not list(project_path.rglob("*.go")):
            return None
    
    # Check for _test.go files
    test_files = list(project_path.rglob("*_test.go"))
    if not test_files:
        return None
    
    return "go test ./... -v"


def detect_make_test(project_dir: str = ".") -> Optional[str]:
    """
    Detect Makefile with test target.
    
    Returns:
        Test command string or None if no test target
    """
    project_path = Path(project_dir).expanduser().absolute()
    
    makefile = project_path / "Makefile"
    if not makefile.exists():
        # Also check for GNUmakefile, makefile
        gnu_makefile = project_path / "GNUmakefile"
        lowercase_makefile = project_path / "makefile"
        
        if gnu_makefile.exists():
            makefile = gnu_makefile
        elif lowercase_makefile.exists():
            makefile = lowercase_makefile
        else:
            return None
    
    content = makefile.read_text()
    
    # Check for test target
    if re.search(r"^[^:]*test\s*:", content, re.MULTILINE):
        return "make test"
    
    return None


def discover_tests(project_dir: str = ".") -> List[Dict]:
    """
    Auto-discover test commands from codebase.
    
    Args:
        project_dir: Path to project directory
    
    Returns:
        List of test command dicts with priority
    """
    commands = []
    
    # Priority order: pytest (Python), npm (JS), cargo (Rust), go (Go), make (general)
    detectors = [
        (detect_pytest, 1, "python"),
        (detect_npm_test, 2, "javascript"),
        (detect_cargo_test, 3, "rust"),
        (detect_go_test, 4, "go"),
        (detect_make_test, 5, "makefile"),
    ]
    
    for detector, priority, language in detectors:
        try:
            cmd = detector(project_dir)
            if cmd:
                commands.append({
                    "command": cmd,
                    "priority": priority,
                    "language": language,
                    "source": detector.__name__
                })
        except Exception as e:
            # Don't fail on individual detector errors
            pass
    
    # Sort by priority
    commands.sort(key=lambda x: x["priority"])
    
    return commands


def get_best_test_command(project_dir: str = ".") -> Optional[str]:
    """
    Get the best test command for a project.
    
    Args:
        project_dir: Path to project directory
    
    Returns:
        Best test command or None
    """
    commands = discover_tests(project_dir)
    return commands[0]["command"] if commands else None


def validate_test_command(command: str, project_dir: str = ".") -> Dict:
    """
    Validate test command by running it (dry-run if possible).
    
    Args:
        command: Test command to validate
        project_dir: Path to project directory
    
    Returns:
        Dict with valid status and details
    """
    try:
        # Try dry-run or help command
        if command.startswith("pytest"):
            result = subprocess.run(
                ["pytest", "--version"],
                cwd=project_dir,
                capture_output=True,
                timeout=5
            )
            return {
                "valid": result.returncode == 0,
                "version": result.stdout.decode().strip(),
                "error": result.stderr.decode().strip() if result.returncode != 0 else None
            }
        
        elif command.startswith("npm"):
            result = subprocess.run(
                ["npm", "--version"],
                cwd=project_dir,
                capture_output=True,
                timeout=5
            )
            return {
                "valid": result.returncode == 0,
                "version": result.stdout.decode().strip(),
                "error": result.stderr.decode().strip() if result.returncode != 0 else None
            }
        
        elif command.startswith("cargo"):
            result = subprocess.run(
                ["cargo", "--version"],
                cwd=project_dir,
                capture_output=True,
                timeout=5
            )
            return {
                "valid": result.returncode == 0,
                "version": result.stdout.decode().strip(),
                "error": result.stderr.decode().strip() if result.returncode != 0 else None
            }
        
        elif command.startswith("go test"):
            result = subprocess.run(
                ["go", "version"],
                cwd=project_dir,
                capture_output=True,
                timeout=5
            )
            return {
                "valid": result.returncode == 0,
                "version": result.stdout.decode().strip(),
                "error": result.stderr.decode().strip() if result.returncode != 0 else None
            }
        
        elif command.startswith("make test"):
            # Check make exists
            result = subprocess.run(
                ["make", "--version"],
                capture_output=True,
                timeout=5
            )
            return {
                "valid": result.returncode == 0,
                "version": result.stdout.decode().strip(),
                "error": result.stderr.decode().strip() if result.returncode != 0 else None
            }
        
        else:
            return {
                "valid": False,
                "error": f"Unknown command format: {command}"
            }
    
    except Exception as e:
        return {
            "valid": False,
            "error": str(e)
        }


def main():
    parser = argparse.ArgumentParser(description="Test Discovery Skill")
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    # discover command
    discover_parser = subparsers.add_parser('discover', help='Discover test commands')
    discover_parser.add_argument('--dir', default='.', help='Project directory')
    discover_parser.add_argument('--json', action='store_true', help='Output as JSON')
    
    # best command
    best_parser = subparsers.add_parser('best', help='Get best test command')
    best_parser.add_argument('--dir', default='.', help='Project directory')
    
    # validate command
    validate_parser = subparsers.add_parser('validate', help='Validate test command')
    validate_parser.add_argument('command', help='Test command to validate')
    validate_parser.add_argument('--dir', default='.', help='Project directory')
    validate_parser.add_argument('--json', action='store_true', help='Output as JSON')
    
    args = parser.parse_args()
    
    if args.command == 'discover':
        commands = discover_tests(args.dir)
        if args.json:
            print(json.dumps(commands, indent=2))
        else:
            print(f"Found {len(commands)} test command(s):")
            for cmd in commands:
                print(f"  - [{cmd['language']}] {cmd['command']} (priority {cmd['priority']})")
    
    elif args.command == 'best':
        best = get_best_test_command(args.dir)
        if best:
            print(best)
        else:
            print("No test command found")
            exit(1)
    
    elif args.command == 'validate':
        result = validate_test_command(args.command, args.dir)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            if result['valid']:
                print(f"✓ Valid (version: {result.get('version', 'unknown')})")
            else:
                print(f"✗ Invalid: {result.get('error', 'unknown error')}")
                exit(1)
    
    else:
        parser.print_help()


if __name__ == "__main__":
    main()