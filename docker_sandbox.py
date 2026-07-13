#!/usr/bin/env python3
"""
Docker Sandbox Wrapper for Eager Hermes
Runs delegate_task executions in isolated containers with workspace mounting.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, Optional, List
from datetime import datetime, timezone


class DockerSandbox:
    """Manages Docker sandbox execution for Hermes agents."""
    
    def __init__(
        self,
        image_name: str = "hermes-sandbox:latest",
        workspace_path: Optional[Path] = None,
        state_dir: Optional[Path] = None,
        network_mode: str = "none",
        timeout: int = 300
    ):
        self.image_name = image_name
        self.workspace_path = workspace_path or Path.cwd()
        self.state_dir = state_dir or Path.home() / ".hermes" / "eager-state"
        self.network_mode = network_mode
        self.timeout = timeout
        
        # Verify Docker is available
        if not self._docker_available():
            raise RuntimeError("Docker is not available. Please install Docker.")
        
        # Verify image exists or can be built
        self._ensure_image()
    
    def _docker_available(self) -> bool:
        """Check if Docker is available."""
        try:
            subprocess.run(
                ["docker", "--version"],
                capture_output=True,
                check=True,
                timeout=5
            )
            return True
        except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
            return False
    
    def _ensure_image(self) -> None:
        """Ensure the sandbox image exists."""
        try:
            # Check if image exists
            subprocess.run(
                ["docker", "image", "inspect", self.image_name],
                capture_output=True,
                check=True,
                timeout=10
            )
        except subprocess.CalledProcessError:
            # Image doesn't exist, build it
            print(f"Sandbox image {self.image_name} not found. Building...")
            self._build_image()
    
    def _build_image(self) -> None:
        """Build the sandbox Docker image."""
        dockerfile_content = """FROM python:3.11-slim

# Install basic development tools
RUN apt-get update && apt-get install -y \\
    git \\
    build-essential \\
    curl \\
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies for Hermes agents
RUN pip install --no-cache-dir \\
    pytest \\
    black \\
    flake8 \\
    mypy \\
    pylint \\
    requests \\
    pyyaml

# Create workspace directory
WORKDIR /workspace

# Set up non-root user for safety
RUN useradd -m -u 1000 agent && \\
    chown -R agent:agent /workspace

USER agent

# Default command
CMD ["bash"]
"""
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='Dockerfile', delete=False) as f:
            f.write(dockerfile_content)
            dockerfile_path = f.name
        
        try:
            build_process = subprocess.run(
                ["docker", "build", "-t", self.image_name, "-f", dockerfile_path, "."],
                capture_output=True,
                text=True,
                timeout=300
            )
            
            if build_process.returncode != 0:
                raise RuntimeError(f"Failed to build Docker image: {build_process.stderr}")
            
            print(f"Successfully built sandbox image: {self.image_name}")
        
        finally:
            os.unlink(dockerfile_path)
    
    def run_command(
        self,
        command: List[str],
        env_vars: Optional[Dict[str, str]] = None,
        working_dir: Optional[Path] = None
    ) -> Dict:
        """
        Run a command inside the sandbox container.
        
        Args:
            command: Command and arguments to run
            env_vars: Environment variables to set in container
            working_dir: Working directory inside container (default: /workspace)
        
        Returns:
            Dict with 'output', 'error', 'exit_code', 'container_id'
        """
        working_dir = working_dir or Path("/workspace")
        
        # Build docker run command
        docker_cmd = [
            "docker", "run",
            "--rm",
            f"--network={self.network_mode}",
            f"--volume={self.workspace_path}:/workspace:rw",
            f"--volume={self.state_dir}:/state:ro",  # Read-only state access
            "--workdir", str(working_dir),
            self.image_name
        ]
        
        # Add environment variables
        if env_vars:
            for key, value in env_vars.items():
                docker_cmd.extend(["--env", f"{key}={value}"])
        
        # Add the command to run
        docker_cmd.extend(command)
        
        try:
            result = subprocess.run(
                docker_cmd,
                capture_output=True,
                text=True,
                timeout=self.timeout
            )
            
            return {
                "output": result.stdout,
                "error": result.stderr,
                "exit_code": result.returncode,
                "success": result.returncode == 0,
                "command": " ".join(command),
                "timestamp": datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
            }
        
        except subprocess.TimeoutExpired:
            return {
                "output": "",
                "error": f"Command timed out after {self.timeout} seconds",
                "exit_code": -1,
                "success": False,
                "command": " ".join(command),
                "timestamp": datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
                "timeout": True
            }
        
        except Exception as e:
            return {
                "output": "",
                "error": str(e),
                "exit_code": -1,
                "success": False,
                "command": " ".join(command),
                "timestamp": datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
            }
    
    def run_test_command(self, test_command: str) -> Dict:
        """
        Run a test command in the sandbox.
        
        Args:
            test_command: Test command string (e.g., "pytest -v tests/")
        
        Returns:
            Dict with test results
        """
        # Parse test command into components
        if test_command.startswith("python3"):
            parts = test_command.split()
            command = parts[1:]  # Remove 'python3' prefix
            command.insert(0, "python3")
        else:
            # Split on spaces for simple commands
            command = test_command.split()
        
        return self.run_command(command)
    
    def run_script(self, script_path: Path, args: Optional[List[str]] = None) -> Dict:
        """
        Run a Python script in the sandbox.
        
        Args:
            script_path: Path to Python script
            args: Additional arguments to pass to script
        
        Returns:
            Dict with execution results
        """
        # Convert to relative path from workspace
        try:
            relative_script = script_path.relative_to(self.workspace_path)
        except ValueError:
            # Script is outside workspace, copy it in
            relative_script = Path(script_path.name)
            # Copy script to workspace
            import shutil
            shutil.copy(script_path, self.workspace_path / script_path.name)
        
        command = ["python3", str(relative_script)]
        if args:
            command.extend(args)
        
        return self.run_command(command)
    
    def cleanup(self) -> None:
        """Clean up Docker resources (stopped containers, unused images)."""
        # Remove stopped containers
        subprocess.run(
            ["docker", "container", "prune", "-f"],
            capture_output=True
        )
        
        # Remove unused images (older than 24 hours)
        subprocess.run(
            ["docker", "image", "prune", "-a", "-f", "--filter", "until=24h"],
            capture_output=True
        )
    
    def get_container_stats(self) -> Dict:
        """Get statistics about Docker resource usage."""
        try:
            # Get system info
            system_info = subprocess.run(
                ["docker", "system", "df"],
                capture_output=True,
                text=True,
                check=True
            )
            
            return {
                "disk_usage": system_info.stdout,
                "timestamp": datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
            }
        
        except subprocess.CalledProcessError as e:
            return {
                "error": str(e),
                "timestamp": datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
            }


class SandboxTaskExecutor:
    """Execute Hermes tasks within Docker sandbox."""
    
    def __init__(self, sandbox: Optional[DockerSandbox] = None):
        self.sandbox = sandbox or DockerSandbox()
    
    def execute_task(
        self,
        task_id: str,
        task_description: str,
        test_command: str,
        working_dir: Optional[Path] = None
    ) -> Dict:
        """
        Execute a task in the sandbox.
        
        Args:
            task_id: Task identifier
            task_description: Task description for the agent
            test_command: Test command to verify completion
            working_dir: Working directory for execution
        
        Returns:
            Dict with execution results and test outcomes
        """
        result = {
            "task_id": task_id,
            "description": task_description,
            "timestamp": datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
            "execution": None,
            "test": None,
            "success": False
        }
        
        # Note: In a real implementation, this would invoke the Hermes agent
        # For now, we'll simulate task execution by running the test command
        # In production, this would call delegate_task within the container
        
        # Run test command to verify task completion
        test_result = self.sandbox.run_test_command(test_command)
        result["test"] = test_result
        
        # Determine overall success
        result["success"] = test_result["success"]
        
        return result
    
    def run_verification_suite(
        self,
        test_commands: List[str]
    ) -> Dict:
        """
        Run multiple test commands as a verification suite.
        
        Args:
            test_commands: List of test commands to run
        
        Returns:
            Dict with suite results
        """
        suite_results = {
            "timestamp": datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
            "total_tests": len(test_commands),
            "passed": 0,
            "failed": 0,
            "results": []
        }
        
        for i, test_command in enumerate(test_commands, 1):
            print(f"Running test {i}/{len(test_commands)}: {test_command}")
            
            test_result = self.sandbox.run_test_command(test_command)
            suite_results["results"].append(test_result)
            
            if test_result["success"]:
                suite_results["passed"] += 1
            else:
                suite_results["failed"] += 1
        
        suite_results["success_rate"] = suite_results["passed"] / suite_results["total_tests"] if suite_results["total_tests"] > 0 else 0.0
        
        return suite_results


def main():
    parser = argparse.ArgumentParser(
        description="Docker sandbox wrapper for Hermes agent execution"
    )
    parser.add_argument(
        '--image',
        type=str,
        default="hermes-sandbox:latest",
        help='Docker image name (default: hermes-sandbox:latest)'
    )
    parser.add_argument(
        '--workspace',
        type=Path,
        default=None,
        help='Workspace path to mount (default: current directory)'
    )
    parser.add_argument(
        '--state-dir',
        type=Path,
        default=None,
        help='State directory path (default: ~/.hermes/eager-state)'
    )
    parser.add_argument(
        '--network',
        type=str,
        default="none",
        help='Docker network mode (default: none)'
    )
    parser.add_argument(
        '--timeout',
        type=int,
        default=300,
        help='Command timeout in seconds (default: 300)'
    )
    
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    # run command
    run_parser = subparsers.add_parser('run', help='Run a command in sandbox')
    run_parser.add_argument('command', nargs='+', help='Command to run')
    
    # test command
    test_parser = subparsers.add_parser('test', help='Run a test command')
    test_parser.add_argument('test_command', help='Test command to run')
    
    # script command
    script_parser = subparsers.add_parser('script', help='Run a Python script')
    script_parser.add_argument('script_path', type=Path, help='Path to Python script')
    script_parser.add_argument('args', nargs='*', help='Script arguments')
    
    # cleanup command
    cleanup_parser = subparsers.add_parser('cleanup', help='Clean up Docker resources')
    
    # stats command
    stats_parser = subparsers.add_parser('stats', help='Get Docker statistics')
    
    args = parser.parse_args()
    
    try:
        # Initialize sandbox
        sandbox = DockerSandbox(
            image_name=args.image,
            workspace_path=args.workspace,
            state_dir=args.state_dir,
            network_mode=args.network,
            timeout=args.timeout
        )
        
        if args.command == 'run':
            result = sandbox.run_command(list(args.command))
            print(json.dumps(result, indent=2))
        
        elif args.command == 'test':
            result = sandbox.run_test_command(args.test_command)
            print(json.dumps(result, indent=2))
        
        elif args.command == 'script':
            result = sandbox.run_script(args.script_path, args.args)
            print(json.dumps(result, indent=2))
        
        elif args.command == 'cleanup':
            sandbox.cleanup()
            print("Docker cleanup complete")
        
        elif args.command == 'stats':
            stats = sandbox.get_container_stats()
            print(json.dumps(stats, indent=2))
        
        else:
            parser.print_help()
    
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()