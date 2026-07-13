#!/usr/bin/env python3
"""
Obsidian Sync for Eager Hermes
Auto-generates project tracking canvas pages and markdown logs for Obsidian vault integration.
"""

import json
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional
from collections import Counter

# Configuration
STATE_DIR = Path.home() / ".hermes" / "eager-state"
TASK_QUEUE = STATE_DIR / "task_queue.md"
PROGRESS = STATE_DIR / "progress.txt"
PROVIDER_METRICS = STATE_DIR / "provider_metrics.json"
PROVIDER_HEALTH = STATE_DIR / "provider_health.json"
OPPORTUNITY_LOG = STATE_DIR / "opportunity_log.json"
OPPORTUNITY_CONVERSION = STATE_DIR / "opportunity_conversion.json"
CHECKPOINT = STATE_DIR / "checkpoint.md"

# Default vault path (user can override via CLI or config)
DEFAULT_VAULT_PATH = Path.home() / "Documents" / "Obsidian" / "Vault"
HERMES_FOLDER_NAME = "Hermes Agent Status"


class ObsidianVault:
    """Manages Obsidian vault operations for Hermes Agent state sync."""
    
    def __init__(self, vault_path: Optional[Path] = None):
        self.vault_path = vault_path or DEFAULT_VAULT_PATH
        self.hermes_folder = self.vault_path / HERMES_FOLDER_NAME
        self.hermes_folder.mkdir(parents=True, exist_ok=True)
        
    def write_status_page(self, content: str) -> Path:
        """Write main Hermes Agent status page."""
        status_path = self.hermes_folder / "Hermes Agent Status.md"
        status_path.write_text(content)
        return status_path
        
    def write_daily_log(self, date_str: str, content: str) -> Path:
        """Write daily engineering log note."""
        daily_log_path = self.hermes_folder / f"Daily Log {date_str}.md"
        daily_log_path.write_text(content)
        return daily_log_path
        
    def write_canvas(self, canvas_name: str, canvas_data: Dict) -> Path:
        """Write Obsidian canvas JSON file."""
        canvas_path = self.hermes_folder / f"{canvas_name}.canvas"
        canvas_path.write_text(json.dumps(canvas_data, indent=2))
        return canvas_path
        
    def write_task_details(self, task_id: str, content: str) -> Path:
        """Write individual task detail page."""
        task_path = self.hermes_folder / f"Task {task_id}.md"
        task_path.write_text(content)
        return task_path


class StateReader:
    """Reads state from eager-state directory."""
    
    @staticmethod
    def read_progress() -> Dict[str, Dict]:
        """Parse progress.txt into structured data."""
        if not PROGRESS.exists():
            return {}
        
        content = PROGRESS.read_text()
        tasks = {}
        
        for line in content.split('\n'):
            line = line.strip()
            if not line or line.startswith('#') or not line.startswith('TASK_'):
                continue
            
            parts = line.split(':', 1)
            if len(parts) == 2:
                task_id, rest = parts
                status_info = rest.strip().split()
                if status_info:
                    tasks[task_id] = {
                        'status': status_info[0],
                        'metadata': ' '.join(status_info[1:])
                    }
        
        return tasks
    
    @staticmethod
    def read_task_queue() -> Dict[str, Dict]:
        """Parse task_queue.md into structured data."""
        if not TASK_QUEUE.exists():
            return {}
        
        content = TASK_QUEUE.read_text()
        tasks = {}
        
        current_task_id = None
        current_task = {}
        
        for line in content.split('\n'):
            if line.startswith('### TASK_'):
                if current_task_id:
                    tasks[current_task_id] = current_task
                current_task_id = line.split()[1]
                current_task = {'id': current_task_id}
            
            elif current_task_id and line.startswith('- **'):
                if '- **Priority**:' in line:
                    current_task['priority'] = int(line.split(':')[1].strip())
                elif '- **Type**:' in line:
                    current_task['type'] = line.split(':')[1].strip()
                elif '- **Description**:' in line:
                    current_task['description'] = line.split(':', 1)[1].strip()
                elif '- **Dependencies**:' in line:
                    deps_str = line.split(':')[1].strip()
                    current_task['dependencies'] = [d.strip() for d in deps_str.split(',') if d.strip() and d != 'None']
                elif '- **Receipt Criteria**:' in line:
                    current_task['receipt_criteria'] = line.split(':', 1)[1].strip()
                elif '- **Test Command**:' in line:
                    current_task['test_command'] = line.split(':', 1)[1].strip().strip('`')
        
        if current_task_id:
            tasks[current_task_id] = current_task
        
        return tasks
    
    @staticmethod
    def read_provider_metrics() -> Dict:
        """Read provider metrics JSON."""
        if not PROVIDER_METRICS.exists():
            return {}
        
        with open(PROVIDER_METRICS, 'r') as f:
            return json.load(f)
    
    @staticmethod
    def read_opportunity_log() -> List[Dict]:
        """Read opportunity discovery log."""
        if not OPPORTUNITY_LOG.exists():
            return []
        
        with open(OPPORTUNITY_LOG, 'r') as f:
            return json.load(f)
    
    @staticmethod
    def read_opportunity_conversion() -> Dict:
        """Read opportunity-to-task conversion stats."""
        if not OPPORTUNITY_CONVERSION.exists():
            return {}
        
        with open(OPPORTUNITY_CONVERSION, 'r') as f:
            return json.load(f)
    
    @staticmethod
    def read_checkpoint() -> str:
        """Read current checkpoint content."""
        if not CHECKPOINT.exists():
            return ""
        
        return CHECKPOINT.read_text()


class MetricsAnalyzer:
    """Analyzes provider metrics and generates summaries."""
    
    @staticmethod
    def calculate_provider_summary(metrics: Dict) -> Dict[str, Dict]:
        """Calculate summary statistics per provider."""
        summaries = {}
        
        for provider, data in metrics.get('providers', {}).items():
            latencies = data.get('latencies', [])
            costs = data.get('costs', [])
            success_count = data.get('success_count', 0)
            failure_count = data.get('failure_count', 0)
            
            total_requests = success_count + failure_count
            
            if latencies:
                avg_latency = sum(latencies) / len(latencies)
                p50_latency = sorted(latencies)[len(latencies) // 2]
                p95_latency = sorted(latencies)[int(len(latencies) * 0.95)] if len(latencies) >= 20 else max(latencies)
                p99_latency = sorted(latencies)[int(len(latencies) * 0.99)] if len(latencies) >= 100 else max(latencies)
            else:
                avg_latency = p50_latency = p95_latency = p99_latency = 0.0
            
            total_cost = sum(costs)
            success_rate = success_count / total_requests if total_requests > 0 else 0.0
            
            summaries[provider] = {
                'total_requests': total_requests,
                'success_rate': success_rate,
                'avg_latency_ms': avg_latency,
                'p50_latency_ms': p50_latency,
                'p95_latency_ms': p95_latency,
                'p99_latency_ms': p99_latency,
                'total_cost_usd': total_cost
            }
        
        return summaries


class CanvasGenerator:
    """Generates Obsidian canvas JSON files."""
    
    @staticmethod
    def generate_task_queue_canvas(tasks: Dict[str, Dict], progress: Dict[str, Dict]) -> Dict:
        """Generate canvas showing task queue with status colors."""
        nodes = []
        edges = []
        
        # Calculate layout positions
        status_groups = {
            'COMPLETED': [],
            'IN_PROGRESS': [],
            'UNDER_REVIEW': [],
            'PENDING': [],
            'FAILED': [],
            'BLOCKED': []
        }
        
        # Group tasks by status
        for task_id, task_info in tasks.items():
            status = progress.get(task_id, {}).get('status', 'PENDING')
            if status not in status_groups:
                status = 'PENDING'
            status_groups[status].append(task_id)
        
        # Assign positions
        x_offset = 0
        y_offsets = {status: 0 for status in status_groups.keys()}
        
        status_colors = {
            'COMPLETED': '#4CAF50',
            'IN_PROGRESS': '#2196F3',
            'UNDER_REVIEW': '#FF9800',
            'PENDING': '#9E9E9E',
            'FAILED': '#F44336',
            'BLOCKED': '#9C27B0'
        }
        
        for status, task_ids in status_groups.items():
            for i, task_id in enumerate(task_ids):
                task_info = tasks[task_id]
                priority = task_info.get('priority', 5)
                
                node = {
                    "id": task_id,
                    "type": "text",
                    "x": x_offset,
                    "y": y_offsets[status],
                    "width": 300,
                    "height": 150,
                    "color": status_colors.get(status, '#9E9E9E'),
                    "text": f"## {task_id}\n\n**Priority**: {priority}\n**Type**: {task_info.get('type', 'N/A')}\n\n{task_info.get('description', 'No description')[:100]}..."
                }
                nodes.append(node)
                
                y_offsets[status] += 200
                
                # Create dependency edges
                for dep_id in task_info.get('dependencies', []):
                    if dep_id in tasks:
                        edge = {
                            "id": f"{dep_id}->{task_id}",
                            "fromNode": dep_id,
                            "toNode": task_id,
                            "color": "#9E9E9E",
                            "label": "depends on"
                        }
                        edges.append(edge)
            
            x_offset += 350
            y_offsets[status] = 0
        
        return {
            "nodes": nodes,
            "edges": edges
        }
    
    @staticmethod
    def generate_provider_canvas(metrics_summary: Dict[str, Dict]) -> Dict:
        """Generate canvas showing provider performance metrics."""
        nodes = []
        edges = []
        
        y_offset = 0
        for provider, summary in metrics_summary.items():
            node = {
                "id": provider,
                "type": "text",
                "x": 0,
                "y": y_offset,
                "width": 400,
                "height": 250,
                "color": "#2196F3",
                "text": f"## {provider}\n\n**Total Requests**: {summary['total_requests']}\n**Success Rate**: {summary['success_rate']:.2%}\n**Avg Latency**: {summary['avg_latency_ms']:.2f}ms\n**P50 Latency**: {summary['p50_latency_ms']:.2f}ms\n**P95 Latency**: {summary['p95_latency_ms']:.2f}ms\n**P99 Latency**: {summary['p99_latency_ms']:.2f}ms\n**Total Cost**: ${summary['total_cost_usd']:.4f}"
            }
            nodes.append(node)
            y_offset += 300
        
        return {"nodes": nodes, "edges": edges}


class ObsidianSync:
    """Main sync orchestration class."""
    
    def __init__(self, vault_path: Optional[Path] = None):
        self.vault = ObsidianVault(vault_path)
        self.state_reader = StateReader()
        self.metrics_analyzer = MetricsAnalyzer()
        self.canvas_generator = CanvasGenerator()
        
    def sync_all(self) -> Dict[str, Path]:
        """Sync all state files to Obsidian vault."""
        results = {}
        
        # Read all state
        progress = self.state_reader.read_progress()
        task_queue = self.state_reader.read_task_queue()
        provider_metrics = self.state_reader.read_provider_metrics()
        opportunity_log = self.state_reader.read_opportunity_log()
        opportunity_conversion = self.state_reader.read_opportunity_conversion()
        checkpoint = self.state_reader.read_checkpoint()
        
        # Generate main status page
        status_content = self.generate_status_page(
            progress, task_queue, provider_metrics, 
            opportunity_log, opportunity_conversion, checkpoint
        )
        results['status_page'] = self.vault.write_status_page(status_content)
        
        # Generate daily log
        date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        daily_log_content = self.generate_daily_log(
            progress, provider_metrics, opportunity_log
        )
        results['daily_log'] = self.vault.write_daily_log(date_str, daily_log_content)
        
        # Generate task queue canvas
        task_canvas = self.canvas_generator.generate_task_queue_canvas(task_queue, progress)
        results['task_canvas'] = self.vault.write_canvas("Task Queue Map", task_canvas)
        
        # Generate provider canvas
        metrics_summary = self.metrics_analyzer.calculate_provider_summary(provider_metrics)
        provider_canvas = self.canvas_generator.generate_provider_canvas(metrics_summary)
        results['provider_canvas'] = self.vault.write_canvas("Provider Metrics", provider_canvas)
        
        return results
    
    def generate_status_page(
        self, progress: Dict, task_queue: Dict, 
        provider_metrics: Dict, opportunity_log: List,
        opportunity_conversion: Dict, checkpoint: str
    ) -> str:
        """Generate main Hermes Agent status page content."""
        timestamp = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
        
        # Calculate task statistics
        total_tasks = len(task_queue)
        completed_tasks = sum(1 for p in progress.values() if p['status'] == 'COMPLETED')
        pending_tasks = sum(1 for p in progress.values() if p['status'] == 'PENDING')
        in_progress_tasks = sum(1 for p in progress.values() if p['status'] == 'IN_PROGRESS')
        
        # Calculate provider metrics
        metrics_summary = self.metrics_analyzer.calculate_provider_summary(provider_metrics)
        
        # Calculate opportunity stats
        total_opportunities = len(opportunity_log)
        conversion_rate = opportunity_conversion.get('conversion_rate', 0.0)
        avg_resolution_time = opportunity_conversion.get('average_resolution_time_hours', 0.0)
        
        content = f"""# Hermes Agent Status

**Last Updated**: {timestamp}

## Executive Summary

| Metric | Value |
|--------|-------|
| Total Tasks | {total_tasks} |
| Completed | {completed_tasks} |
| In Progress | {in_progress_tasks} |
| Pending | {pending_tasks} |
| Completion Rate | {(completed_tasks/total_tasks*100):.1f}% |

## Provider Performance

"""
        
        for provider, summary in metrics_summary.items():
            content += f"""### {provider}

- **Total Requests**: {summary['total_requests']}
- **Success Rate**: {summary['success_rate']:.2%}
- **Avg Latency**: {summary['avg_latency_ms']:.2f}ms
- **P95 Latency**: {summary['p95_latency_ms']:.2f}ms
- **Total Cost**: ${summary['total_cost_usd']:.4f}

"""
        
        content += f"""## Opportunity Discovery

- **Total Opportunities**: {total_opportunities}
- **Conversion Rate**: {conversion_rate:.2%}
- **Avg Resolution Time**: {avg_resolution_time:.2f}h

## Current Checkpoint

{checkpoint}

## Recent Activity

### Completed Tasks

"""
        
        # Add recent completed tasks (last 5)
        completed_task_ids = [
            task_id for task_id, p in progress.items() 
            if p['status'] == 'COMPLETED'
        ][:5]
        
        for task_id in completed_task_ids:
            task_info = task_queue.get(task_id, {})
            content += f"- **{task_id}**: {task_info.get('description', 'No description')[:80]}...\n"
        
        content += "\n### Active Tasks\n"
        
        # Add in progress tasks
        in_progress_task_ids = [
            task_id for task_id, p in progress.items() 
            if p['status'] == 'IN_PROGRESS'
        ]
        
        if in_progress_task_ids:
            for task_id in in_progress_task_ids:
                task_info = task_queue.get(task_id, {})
                content += f"- **{task_id}**: {task_info.get('description', 'No description')[:80]}...\n"
        else:
            content += "- No active tasks\n"
        
        content += f"""
## Visualizations

- [[Task Queue Map.canvas]] - Visual task dependency graph
- [[Provider Metrics.canvas]] - Provider performance visualization

## Links

- [[Daily Log {datetime.now(timezone.utc).strftime("%Y-%m-%d")}.md]] - Today's detailed log

---

*Auto-generated by Eager Hermes Obsidian Sync*
"""
        
        return content
    
    def generate_daily_log(
        self, progress: Dict, 
        provider_metrics: Dict, 
        opportunity_log: List
    ) -> str:
        """Generate daily engineering log content."""
        date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        timestamp = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
        
        # Calculate metrics
        metrics_summary = self.metrics_analyzer.calculate_provider_summary(provider_metrics)
        
        # Filter today's opportunities
        today_opportunities = [
            opp for opp in opportunity_log 
            if opp.get('timestamp', '').startswith(date_str)
        ]
        
        content = f"""# Daily Engineering Log - {date_str}

**Generated**: {timestamp}

## Agent Performance

### Provider Metrics

"""
        
        for provider, summary in metrics_summary.items():
            content += f"""#### {provider}

| Metric | Value |
|--------|-------|
| Total Requests | {summary['total_requests']} |
| Success Rate | {summary['success_rate']:.2%} |
| Avg Latency | {summary['avg_latency_ms']:.2f}ms |
| P95 Latency | {summary['p95_latency_ms']:.2f}ms |
| Cost | ${summary['total_cost_usd']:.4f} |

"""
        
        content += "## Task Activity\n\n"
        
        # Today's completed tasks
        completed_today = [
            task_id for task_id, p in progress.items() 
            if p['status'] == 'COMPLETED' and date_str in p.get('metadata', '')
        ]
        
        if completed_today:
            content += "### Completed Today\n\n"
            for task_id in completed_today:
                task_queue = self.state_reader.read_task_queue()
                task_info = task_queue.get(task_id, {})
                content += f"- **{task_id}**: {task_info.get('description', 'No description')[:100]}...\n"
            content += "\n"
        else:
            content += "### Completed Today\n\nNo tasks completed today.\n\n"
        
        # Today's opportunities
        if today_opportunities:
            content += "### Opportunities Discovered\n\n"
            for opp in today_opportunities[:5]:  # Last 5 opportunities
                content += f"- **{opp.get('title', 'Unknown')}**: {opp.get('description', 'No description')[:80]}...\n"
            content += "\n"
        
        content += f"""## System Health

### Storage Usage
- State directory: `~/.hermes/eager-state/`
- Total tasks tracked: {len(progress)}
- Provider configs: {len(provider_metrics.get('providers', {}))}

## Notes and Observations

*Add manual observations here*

---

*Auto-generated by Eager Hermes Obsidian Sync*
"""
        
        return content


def main():
    parser = argparse.ArgumentParser(
        description="Sync Eager Hermes state to Obsidian vault"
    )
    parser.add_argument(
        '--vault-path', 
        type=Path, 
        default=None,
        help='Path to Obsidian vault (default: ~/Documents/Obsidian/Vault)'
    )
    parser.add_argument(
        '--status-only',
        action='store_true',
        help='Only sync status page (skip daily log and canvases)'
    )
    parser.add_argument(
        '--daily-only',
        action='store_true',
        help='Only sync daily log'
    )
    parser.add_argument(
        '--canvases-only',
        action='store_true',
        help='Only sync canvas files'
    )
    
    args = parser.parse_args()
    
    sync = ObsidianSync(args.vault_path)
    
    try:
        if args.status_only:
            # Sync only status page
            progress = StateReader.read_progress()
            task_queue = StateReader.read_task_queue()
            provider_metrics = StateReader.read_provider_metrics()
            opportunity_log = StateReader.read_opportunity_log()
            opportunity_conversion = StateReader.read_opportunity_conversion()
            checkpoint = StateReader.read_checkpoint()
            
            status_content = sync.generate_status_page(
                progress, task_queue, provider_metrics,
                opportunity_log, opportunity_conversion, checkpoint
            )
            result = sync.vault.write_status_page(status_content)
            print(f"Status page written: {result}")
            
        elif args.daily_only:
            # Sync only daily log
            progress = StateReader.read_progress()
            provider_metrics = StateReader.read_provider_metrics()
            opportunity_log = StateReader.read_opportunity_log()
            
            date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            daily_log_content = sync.generate_daily_log(
                progress, provider_metrics, opportunity_log
            )
            result = sync.vault.write_daily_log(date_str, daily_log_content)
            print(f"Daily log written: {result}")
            
        elif args.canvases_only:
            # Sync only canvases
            task_queue = StateReader.read_task_queue()
            progress = StateReader.read_progress()
            provider_metrics = StateReader.read_provider_metrics()
            
            # Task queue canvas
            task_canvas = sync.canvas_generator.generate_task_queue_canvas(
                task_queue, progress
            )
            result1 = sync.vault.write_canvas("Task Queue Map", task_canvas)
            
            # Provider metrics canvas
            metrics_summary = sync.metrics_analyzer.calculate_provider_summary(
                provider_metrics
            )
            provider_canvas = sync.canvas_generator.generate_provider_canvas(
                metrics_summary
            )
            result2 = sync.vault.write_canvas("Provider Metrics", provider_canvas)
            
            print(f"Canvases written: {result1}, {result2}")
            
        else:
            # Sync everything
            results = sync.sync_all()
            print("Obsidian sync complete:")
            for name, path in results.items():
                print(f"  {name}: {path}")
    
    except Exception as e:
        print(f"Error during sync: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()