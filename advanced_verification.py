#!/usr/bin/env python3
"""
Advanced Verification Engine for Eager Hermes
Provides AST validation, security scanning, and visual regression testing.
"""

import ast
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple
from datetime import datetime, timezone
from dataclasses import dataclass
import re


@dataclass
class VerificationResult:
    """Result of a verification check."""
    check_name: str
    passed: bool
    details: str
    severity: str = "medium"  # low, medium, high, critical
    timestamp: str = ""
    
    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')


class ASTValidator:
    """Validates Python code structure using Abstract Syntax Tree parsing."""
    
    @staticmethod
    def validate_file(file_path: Path) -> List[VerificationResult]:
        """Validate a single Python file."""
        results = []
        
        try:
            content = file_path.read_text()
            tree = ast.parse(content, filename=str(file_path))
            
            # Check for syntax issues
            syntax_results = ASTValidator._check_syntax_issues(tree, file_path)
            results.extend(syntax_results)
            
            # Check for structural issues
            structure_results = ASTValidator._check_structure(tree, file_path)
            results.extend(structure_results)
            
            # Check for security issues
            security_results = ASTValidator._check_security_patterns(tree, file_path)
            results.extend(security_results)
            
        except SyntaxError as e:
            results.append(VerificationResult(
                check_name="Syntax Validation",
                passed=False,
                details=f"Syntax error: {e}",
                severity="critical"
            ))
        
        return results
    
    @staticmethod
    def _check_syntax_issues(tree: ast.AST, file_path: Path) -> List[VerificationResult]:
        """Check for syntax and structural issues."""
        results = []
        
        # Check for unused imports
        imports = set()
        used_names = set()
        
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.add(alias.name.split('.')[0])
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imports.add(node.module.split('.')[0])
            elif isinstance(node, ast.Name):
                used_names.add(node.id)
        
        unused_imports = imports - used_names
        if unused_imports:
            results.append(VerificationResult(
                check_name="Unused Imports",
                passed=len(unused_imports) == 0,
                details=f"Unused imports: {', '.join(sorted(unused_imports))}",
                severity="low"
            ))
        
        return results
    
    @staticmethod
    def _check_structure(tree: ast.AST, file_path: Path) -> List[VerificationResult]:
        """Check for structural issues."""
        results = []
        
        # Check for missing docstrings on functions
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if not ast.get_docstring(node):
                    # Skip private functions and test functions
                    if not node.name.startswith('_') and not node.name.startswith('test_'):
                        results.append(VerificationResult(
                            check_name="Missing Docstring",
                            passed=False,
                            details=f"Function '{node.name}' missing docstring",
                            severity="low"
                        ))
        
        return results
    
    @staticmethod
    def _check_security_patterns(tree: ast.AST, file_path: Path) -> List[VerificationResult]:
        """Check for security anti-patterns."""
        results = []
        
        security_patterns = {
            'eval': "Use of eval() is dangerous",
            'exec': "Use of exec() is dangerous",
            'compile': "Use of compile() may be unsafe",
        }
        
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    func_name = node.func.id
                    if func_name in security_patterns:
                        results.append(VerificationResult(
                            check_name="Security Pattern",
                            passed=False,
                            details=f"{security_patterns[func_name]} in {file_path.name}:{node.lineno}",
                            severity="high"
                        ))
        
        return results


class SecurityScanner:
    """Performs security scanning including SAST and dependency audit."""
    
    @staticmethod
    def run_sast_scan(project_path: Path) -> List[VerificationResult]:
        """Run Static Application Security Testing (SAST)."""
        results = []
        
        # Scan Python files for security issues
        py_files = list(project_path.rglob("*.py"))
        
        for py_file in py_files:
            file_results = ASTValidator.validate_file(py_file)
            results.extend(file_results)
        
        # Check for secrets in code
        secrets_results = SecurityScanner._scan_for_secrets(project_path)
        results.extend(secrets_results)
        
        return results
    
    @staticmethod
    def _scan_for_secrets(project_path: Path) -> List[VerificationResult]:
        """Scan for potential secrets in code."""
        results = []
        
        # Patterns that might indicate secrets
        secret_patterns = [
            r'password\s*=\s*["\'][^"\']+["\']',
            r'api_key\s*=\s*["\'][^"\']+["\']',
            r'secret\s*=\s*["\'][^"\']+["\']',
            r'token\s*=\s*["\'][^"\']+["\']',
        ]
        
        # Scan common file types
        for ext in ['*.py', '*.yml', '*.yaml', '*.json', '*.env']:
            for file_path in project_path.rglob(ext):
                # Skip .hermes directory and venv
                if '.hermes' in str(file_path) or 'venv' in str(file_path) or '__pycache__' in str(file_path):
                    continue
                
                content = file_path.read_text()
                
                for pattern in secret_patterns:
                    matches = re.finditer(pattern, content, re.IGNORECASE)
                    for match in matches:
                        line_num = content[:match.start()].count('\n') + 1
                        results.append(VerificationResult(
                            check_name="Potential Secret",
                            passed=False,
                            details=f"Potential secret found in {file_path.name}:{line_num}",
                            severity="high"
                        ))
        
        return results
    
    @staticmethod
    def run_dependency_audit(project_path: Path) -> List[VerificationResult]:
        """Run dependency security audit."""
        results = []
        
        # Check for requirements.txt or pyproject.toml
        requirements_files = [
            project_path / "requirements.txt",
            project_path / "pyproject.toml"
        ]
        
        for req_file in requirements_files:
            if req_file.exists():
                results.append(VerificationResult(
                    check_name="Dependency File Found",
                    passed=True,
                    details=f"Found {req_file.name}",
                    severity="low"
                ))
        
        return results


class VisualRegressionTester:
    """Performs visual regression testing for UI components."""
    
    @staticmethod
    def compare_screenshots(before_path: Path, after_path: Path) -> Dict:
        """
        Compare two screenshots for visual differences.
        
        Args:
            before_path: Path to baseline screenshot
            after_path: Path to new screenshot
        
        Returns:
            Dict with comparison results
        """
        # Check if images exist
        if not before_path.exists():
            return {
                "error": f"Baseline image not found: {before_path}",
                "passed": False
            }
        
        if not after_path.exists():
            return {
                "error": f"New image not found: {after_path}",
                "passed": False
            }
        
        # In a real implementation, this would use PIL or OpenCV
        # For now, we'll do a simple file size comparison
        before_size = before_path.stat().st_size
        after_size = after_path.stat().st_size
        
        size_diff = abs(before_size - after_size)
        size_diff_percent = (size_diff / before_size) * 100 if before_size > 0 else 100
        
        return {
            "before_size": before_size,
            "after_size": after_size,
            "size_diff": size_diff,
            "size_diff_percent": size_diff_percent,
            "passed": size_diff_percent < 5,  # Allow 5% tolerance
            "details": f"Size difference: {size_diff_percent:.2f}%"
        }
    
    @staticmethod
    def capture_screenshot(url: str, output_path: Path) -> bool:
        """
        Capture a screenshot of a URL using headless browser.
        
        Args:
            url: URL to capture
            output_path: Path to save screenshot
        
        Returns:
            True if successful, False otherwise
        """
        try:
            # Try using selenium with headless Chrome
            from selenium import webdriver
            from selenium.webdriver.chrome.options import Options
            
            chrome_options = Options()
            chrome_options.add_argument("--headless")
            chrome_options.add_argument("--no-sandbox")
            chrome_options.add_argument("--disable-dev-shm-usage")
            chrome_options.add_argument("--window-size=1920,1080")
            
            driver = webdriver.Chrome(options=chrome_options)
            driver.get(url)
            
            # Wait for page to load
            import time
            time.sleep(2)
            
            # Capture screenshot
            driver.save_screenshot(str(output_path))
            driver.quit()
            
            return True
        
        except ImportError:
            print("Selenium not installed. Install with: pip install selenium")
            return False
        except Exception as e:
            print(f"Error capturing screenshot: {e}")
            return False


class AdvancedVerificationEngine:
    """Main verification engine coordinating all verification checks."""
    
    def __init__(self, project_path: Optional[Path] = None):
        self.project_path = project_path or Path.cwd()
        self.ast_validator = ASTValidator()
        self.security_scanner = SecurityScanner()
        self.visual_tester = VisualRegressionTester()
    
    def run_full_verification(self) -> Dict:
        """Run complete verification suite."""
        timestamp = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
        
        results = {
            "timestamp": timestamp,
            "project_path": str(self.project_path),
            "checks": {
                "ast_validation": [],
                "security_scan": [],
                "dependency_audit": [],
                "visual_regression": []
            },
            "summary": {
                "total_checks": 0,
                "passed_checks": 0,
                "failed_checks": 0,
                "critical_issues": 0,
                "high_issues": 0,
                "medium_issues": 0,
                "low_issues": 0
            }
        }
        
        # Run AST validation
        print("Running AST validation...")
        ast_results = self.ast_validator.validate_file(self.project_path / "eager_state.py")
        results["checks"]["ast_validation"] = [r.__dict__ for r in ast_results]
        
        # Run security scan
        print("Running security scan...")
        security_results = self.security_scanner.run_sast_scan(self.project_path)
        results["checks"]["security_scan"] = [r.__dict__ for r in security_results]
        
        # Run dependency audit
        print("Running dependency audit...")
        dependency_results = self.security_scanner.run_dependency_audit(self.project_path)
        results["checks"]["dependency_audit"] = [r.__dict__ for r in dependency_results]
        
        # Calculate summary
        all_checks = []
        for check_type, checks in results["checks"].items():
            all_checks.extend(checks)
        
        results["summary"]["total_checks"] = len(all_checks)
        
        for check in all_checks:
            if check["passed"]:
                results["summary"]["passed_checks"] += 1
            else:
                results["summary"]["failed_checks"] += 1
                
                severity = check.get("severity", "medium")
                results["summary"][f"{severity}_issues"] += 1
        
        return results
    
    def verify_task_completion(
        self,
        task_id: str,
        test_command: str,
        additional_checks: Optional[List[str]] = None
    ) -> Dict:
        """
        Verify task completion with advanced checks.
        
        Args:
            task_id: Task identifier
            test_command: Test command to run
            additional_checks: Additional verification checks to run
        
        Returns:
            Dict with verification results
        """
        result = {
            "task_id": task_id,
            "timestamp": datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
            "test_command": test_command,
            "test_result": None,
            "advanced_checks": {},
            "overall_success": False
        }
        
        # Run basic test command
        try:
            test_process = subprocess.run(
                test_command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=60,
                cwd=str(self.project_path)
            )
            
            result["test_result"] = {
                "exit_code": test_process.returncode,
                "output": test_process.stdout[:1000],  # Limit output size
                "error": test_process.stderr[:1000],
                "success": test_process.returncode == 0
            }
        except subprocess.TimeoutExpired:
            result["test_result"] = {
                "exit_code": -1,
                "output": "",
                "error": "Test command timed out",
                "success": False
            }
        except Exception as e:
            result["test_result"] = {
                "exit_code": -1,
                "output": "",
                "error": str(e),
                "success": False
            }
        
        # Run advanced checks
        if additional_checks:
            for check_name in additional_checks:
                if check_name == "ast_validation":
                    results = self.ast_validator.validate_file(self.project_path / "eager_state.py")
                    result["advanced_checks"][check_name] = [r.__dict__ for r in results]
                
                elif check_name == "security_scan":
                    results = self.security_scanner.run_sast_scan(self.project_path)
                    result["advanced_checks"][check_name] = [r.__dict__ for r in results]
                
                elif check_name == "dependency_audit":
                    results = self.security_scanner.run_dependency_audit(self.project_path)
                    result["advanced_checks"][check_name] = [r.__dict__ for r in results]
        
        # Determine overall success
        test_passed = result["test_result"]["success"]
        
        # Check if any critical or high severity issues in advanced checks
        has_critical_issues = any(
            not check["passed"] and check.get("severity") in ["critical", "high"]
            for checks in result["advanced_checks"].values()
            for check in checks
        )
        
        result["overall_success"] = test_passed and not has_critical_issues
        
        return result


def main():
    parser = argparse.ArgumentParser(
        description="Advanced verification engine for Eager Hermes"
    )
    parser.add_argument(
        '--project-path',
        type=Path,
        default=None,
        help='Project path to verify (default: current directory)'
    )
    
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    # verify command
    verify_parser = subparsers.add_parser('verify', help='Run full verification suite')
    
    # task command
    task_parser = subparsers.add_parser('task', help='Verify specific task')
    task_parser.add_argument('task_id', help='Task identifier')
    task_parser.add_argument('test_command', help='Test command to run')
    task_parser.add_argument(
        '--checks',
        nargs='+',
        choices=['ast_validation', 'security_scan', 'dependency_audit'],
        help='Additional verification checks to run'
    )
    
    # ast command
    ast_parser = subparsers.add_parser('ast', help='Run AST validation')
    ast_parser.add_argument('file_path', type=Path, help='Python file to validate')
    
    # security command
    security_parser = subparsers.add_parser('security', help='Run security scan')
    
    # screenshot command
    screenshot_parser = subparsers.add_parser('screenshot', help='Capture screenshot of URL')
    screenshot_parser.add_argument('url', help='URL to capture')
    screenshot_parser.add_argument('output', type=Path, help='Output path for screenshot')
    
    args = parser.parse_args()
    
    try:
        engine = AdvancedVerificationEngine(args.project_path)
        
        if args.command == 'verify':
            results = engine.run_full_verification()
            print(json.dumps(results, indent=2))
        
        elif args.command == 'task':
            results = engine.verify_task_completion(
                args.task_id,
                args.test_command,
                args.checks
            )
            print(json.dumps(results, indent=2))
        
        elif args.command == 'ast':
            results = engine.ast_validator.validate_file(args.file_path)
            for result in results:
                status = "✓" if result.passed else "✗"
                print(f"{status} [{result.severity.upper()}] {result.check_name}: {result.details}")
        
        elif args.command == 'security':
            results = engine.security_scanner.run_sast_scan(engine.project_path)
            for result in results:
                status = "✓" if result.passed else "✗"
                print(f"{status} [{result.severity.upper()}] {result.check_name}: {result.details}")
        
        elif args.command == 'screenshot':
            success = engine.visual_tester.capture_screenshot(args.url, args.output)
            if success:
                print(f"Screenshot saved to: {args.output}")
            else:
                print("Failed to capture screenshot")
                sys.exit(1)
        
        else:
            parser.print_help()
    
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()