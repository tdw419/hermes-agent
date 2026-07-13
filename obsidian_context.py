#!/usr/bin/env python3
"""
Obsidian Context Skill for Eager Hermes
Loads Obsidian vault link graph, backlinks, and tags for rich context during session initialization.
"""

import json
import argparse
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set
from collections import defaultdict, Counter
import re

# Configuration
DEFAULT_VAULT_PATH = Path.home() / "Documents" / "Obsidian" / "Vault"


class ObsidianContextLoader:
    """Loads and analyzes Obsidian vault for context enrichment."""
    
    def __init__(self, vault_path: Optional[Path] = None):
        self.vault_path = vault_path or DEFAULT_VAULT_PATH
        if not self.vault_path.exists():
            raise ValueError(f"Vault path does not exist: {self.vault_path}")
        
        self.markdown_files: List[Path] = []
        self.canvas_files: List[Path] = []
        self.link_graph: Dict[str, Set[str]] = defaultdict(set)
        self.backlink_graph: Dict[str, Set[str]] = defaultdict(set)
        self.tags: Dict[str, Set[str]] = defaultdict(set)
        self.file_metadata: Dict[str, Dict] = {}
        
    def scan_vault(self) -> None:
        """Scan vault for markdown and canvas files."""
        self.markdown_files = list(self.vault_path.rglob("*.md"))
        self.canvas_files = list(self.vault_path.rglob("*.canvas"))
        
        print(f"Found {len(self.markdown_files)} markdown files")
        print(f"Found {len(self.canvas_files)} canvas files")
    
    def parse_frontmatter(self, content: str) -> Dict:
        """Parse YAML frontmatter from markdown content."""
        frontmatter = {}
        
        if not content.startswith('---'):
            return frontmatter
        
        # Extract frontmatter content
        end_marker = content.find('---', 3)
        if end_marker == -1:
            return frontmatter
        
        frontmatter_text = content[3:end_marker].strip()
        
        # Parse key-value pairs
        for line in frontmatter_text.split('\n'):
            if ':' in line:
                key, value = line.split(':', 1)
                frontmatter[key.strip().lower()] = value.strip()
        
        return frontmatter
    
    def extract_links(self, content: str, source_file: str) -> Set[str]:
        """Extract wiki-style [[links]] from markdown content."""
        links = set()
        
        # Match [[link]] or [[link|alias]]
        wiki_links = re.findall(r'\[\[([^\]]+)\]\]', content)
        
        for link in wiki_links:
            # Split on pipe to handle aliases
            clean_link = link.split('|')[0].strip()
            if clean_link:
                links.add(clean_link)
        
        return links
    
    def extract_tags(self, content: str, source_file: str) -> Set[str]:
        """Extract #tags from markdown content."""
        tags = set()
        
        # Match #hashtags (but not within code blocks)
        lines = content.split('\n')
        in_code_block = False
        
        for line in lines:
            # Check for code block markers
            if line.strip().startswith('```'):
                in_code_block = not in_code_block
                continue
            
            if in_code_block:
                continue
            
            # Extract tags
            hashtags = re.findall(r'#(\w+)', line)
            tags.update(hashtags)
        
        return tags
    
    def build_link_graph(self) -> None:
        """Build link graph and backlink graph from markdown files."""
        for md_file in self.markdown_files:
            relative_path = md_file.relative_to(self.vault_path)
            file_key = str(relative_path).replace('.md', '')
            
            content = md_file.read_text()
            
            # Extract metadata
            frontmatter = self.parse_frontmatter(content)
            self.file_metadata[file_key] = {
                'path': str(md_file),
                'frontmatter': frontmatter,
                'size': len(content),
                'modified': md_file.stat().st_mtime
            }
            
            # Extract links
            links = self.extract_links(content, file_key)
            self.link_graph[file_key] = links
            
            # Build backlinks
            for link in links:
                self.backlink_graph[link].add(file_key)
            
            # Extract tags
            tags = self.extract_tags(content, file_key)
            self.tags[file_key] = tags
    
    def get_file_context(self, file_name: str, depth: int = 2) -> Dict:
        """Get context for a specific file including links and backlinks."""
        file_key = file_name.replace('.md', '')
        
        context = {
            'file': file_key,
            'metadata': self.file_metadata.get(file_key, {}),
            'outgoing_links': list(self.link_graph.get(file_key, set())),
            'backlinks': list(self.backlink_graph.get(file_key, set())),
            'tags': list(self.tags.get(file_key, set())),
            'linked_files': {}
        }
        
        # Get context for linked files (recursively)
        if depth > 0:
            for linked_file in context['outgoing_links']:
                context['linked_files'][linked_file] = self.get_file_context(
                    linked_file, depth - 1
                )
        
        return context
    
    def search_by_tag(self, tag: str) -> List[Dict]:
        """Search for files with a specific tag."""
        results = []
        
        for file_key, file_tags in self.tags.items():
            if tag in file_tags:
                results.append({
                    'file': file_key,
                    'tags': list(file_tags),
                    'metadata': self.file_metadata.get(file_key, {})
                })
        
        # Sort by modification time (most recent first)
        results.sort(
            key=lambda x: x['metadata'].get('modified', 0),
            reverse=True
        )
        
        return results
    
    def get_tag_cloud(self, limit: int = 20) -> List[tuple]:
        """Get most common tags across all files."""
        tag_counter = Counter()
        
        for file_tags in self.tags.values():
            tag_counter.update(file_tags)
        
        return tag_counter.most_common(limit)
    
    def get_orphan_files(self) -> List[str]:
        """Find files with no backlinks (orphan pages)."""
        orphans = []
        
        for file_key in self.link_graph.keys():
            if not self.backlink_graph.get(file_key):
                orphans.append(file_key)
        
        return orphans
    
    def get_hubs(self, min_links: int = 5) -> List[Dict]:
        """Find hub files (files with many backlinks)."""
        hubs = []
        
        for file_key, backlinks in self.backlink_graph.items():
            if len(backlinks) >= min_links:
                hubs.append({
                    'file': file_key,
                    'backlink_count': len(backlinks),
                    'outgoing_links': len(self.link_graph.get(file_key, set())),
                    'backlinks': list(backlinks)
                })
        
        # Sort by backlink count (most connected first)
        hubs.sort(key=lambda x: x['backlink_count'], reverse=True)
        
        return hubs
    
    def generate_context_summary(self, file_name: Optional[str] = None) -> str:
        """Generate a context summary for session initialization."""
        summary = []
        
        # Vault statistics
        summary.append(f"## Obsidian Vault Context")
        summary.append(f"- **Total Files**: {len(self.markdown_files)}")
        summary.append(f"- **Canvas Files**: {len(self.canvas_files)}")
        summary.append(f"- **Total Tags**: {len(set(tag for tags in self.tags.values() for tag in tags))}")
        summary.append("")
        
        # Tag cloud
        tag_cloud = self.get_tag_cloud(10)
        if tag_cloud:
            summary.append("### Top Tags")
            summary.append(", ".join([f"#{tag} ({count})" for tag, count in tag_cloud]))
            summary.append("")
        
        # Hub files
        hubs = self.get_hubs(min_links=3)
        if hubs:
            summary.append("### Hub Files (Most Connected)")
            for hub in hubs[:5]:
                summary.append(f"- [[{hub['file']}]]: {hub['backlink_count']} backlinks, {hub['outgoing_links']} outgoing links")
            summary.append("")
        
        # Orphan files
        orphans = self.get_orphan_files()
        if orphans:
            summary.append(f"### Orphan Files ({len(orphans)} pages with no backlinks)")
            for orphan in orphans[:10]:
                summary.append(f"- [[{orphan}]]")
            summary.append("")
        
        # Specific file context
        if file_name:
            file_context = self.get_file_context(file_name, depth=1)
            summary.append(f"### Context for [[{file_name}]]")
            summary.append(f"- **Tags**: {', '.join(f'#{tag}' for tag in file_context['tags'])}")
            summary.append(f"- **Backlinks**: {len(file_context['backlinks'])} pages link here")
            summary.append(f"- **Outgoing Links**: {len(file_context['outgoing_links'])} pages linked")
            summary.append("")
        
        return "\n".join(summary)


class ObsidianCommands:
    """Implements Obsidian slash commands: /my-world, /today, /close, /challenge, /connect."""
    
    def __init__(self, vault_path: Optional[Path] = None):
        self.loader = ObsidianContextLoader(vault_path)
        self.loader.scan_vault()
        self.loader.build_link_graph()
    
    def my_world(self) -> str:
        """Load comprehensive vault context - /my-world command."""
        return self.loader.generate_context_summary()
    
    def today(self) -> str:
        """Load today's daily log - /today command."""
        from datetime import datetime, timezone
        today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        daily_log_files = [
            f for f in self.loader.markdown_files
            if today_str in f.name.lower()
        ]
        
        if daily_log_files:
            context = "## Today's Daily Log\n\n"
            for log_file in daily_log_files[:3]:
                relative_path = log_file.relative_to(self.loader.vault_path)
                file_key = str(relative_path).replace('.md', '')
                file_context = self.loader.get_file_context(file_key, depth=0)
                
                context += f"### [[{file_key}]]\n\n"
                context += f"- **Size**: {file_context['metadata'].get('size', 0)} chars\n"
                context += f"- **Tags**: {', '.join(f'#{tag}' for tag in file_context['tags'])}\n"
                if file_context['backlinks']:
                    context += f"- **Linked from**: {len(file_context['backlinks'])} pages\n"
                context += "\n"
            
            return context
        else:
            return f"## Today's Daily Log\n\nNo daily log found for {today_str}."
    
    def close(self, topic: str) -> str:
        """Find all notes related to a topic and summarize - /close command."""
        # Search in filenames and content
        related_files = []
        
        for md_file in self.loader.markdown_files:
            content = md_file.read_text().lower()
            if topic.lower() in content or topic.lower() in md_file.name.lower():
                relative_path = md_file.relative_to(self.loader.vault_path)
                file_key = str(relative_path).replace('.md', '')
                
                related_files.append({
                    'file': file_key,
                    'backlinks': len(self.loader.backlink_graph.get(file_key, set())),
                    'tags': list(self.loader.tags.get(file_key, set()))
                })
        
        if not related_files:
            return f"## Topic: {topic}\n\nNo notes found related to this topic."
        
        # Sort by connection count
        related_files.sort(key=lambda x: x['backlinks'], reverse=True)
        
        context = f"## Topic: {topic}\n\n"
        context += f"Found {len(related_files)} related notes:\n\n"
        
        for file_info in related_files[:10]:
            context += f"- [[{file_info['file']}]]"
            if file_info['tags']:
                context += f" ({', '.join(f'#{tag}' for tag in file_info['tags'])})"
            if file_info['backlinks'] > 0:
                context += f" - {file_info['backlinks']} backlinks"
            context += "\n"
        
        return context
    
    def challenge(self, query: str) -> str:
        """Find files that challenge or contradict a query - /challenge command."""
        challenge_keywords = ['critique', 'challenge', 'counter', 'however', 'but', 'alternative', 'opposing', 'critical']
        
        challenging_files = []
        
        for md_file in self.loader.markdown_files:
            content = md_file.read_text().lower()
            
            # Check if file contains query and challenge keywords
            if query.lower() in content:
                challenge_score = sum(1 for keyword in challenge_keywords if keyword in content)
                
                if challenge_score > 0:
                    relative_path = md_file.relative_to(self.loader.vault_path)
                    file_key = str(relative_path).replace('.md', '')
                    
                    challenging_files.append({
                        'file': file_key,
                        'score': challenge_score
                    })
        
        if not challenging_files:
            return f"## Challenge: {query}\n\nNo challenging perspectives found."
        
        # Sort by challenge score
        challenging_files.sort(key=lambda x: x['score'], reverse=True)
        
        context = f"## Challenge: {query}\n\n"
        context += f"Found {len(challenging_files)} notes with challenging perspectives:\n\n"
        
        for file_info in challenging_files[:5]:
            context += f"- [[{file_info['file']}]] (challenge score: {file_info['score']})\n"
        
        return context
    
    def connect(self, concept1: str, concept2: str) -> str:
        """Find connections between two concepts - /connect command."""
        context = f"## Connections: {concept1} ↔ {concept2}\n\n"
        
        # Find files mentioning both concepts
        connected_files = []
        
        for md_file in self.loader.markdown_files:
            content = md_file.read_text().lower()
            
            if concept1.lower() in content and concept2.lower() in content:
                relative_path = md_file.relative_to(self.loader.vault_path)
                file_key = str(relative_path).replace('.md', '')
                
                connected_files.append({
                    'file': file_key,
                    'backlinks': len(self.loader.backlink_graph.get(file_key, set()))
                })
        
        if connected_files:
            context += f"### Direct Connections ({len(connected_files)} files)\n\n"
            for file_info in connected_files[:10]:
                context += f"- [[{file_info['file']}]]\n"
        else:
            context += "### Direct Connections\n\nNo files mention both concepts directly.\n\n"
        
        # Find files for each concept separately
        concept1_files = [
            str(f.relative_to(self.loader.vault_path)).replace('.md', '')
            for f in self.loader.markdown_files
            if concept1.lower() in f.read_text().lower()
        ]
        
        concept2_files = [
            str(f.relative_to(self.loader.vault_path)).replace('.md', '')
            for f in self.loader.markdown_files
            if concept2.lower() in f.read_text().lower()
        ]
        
        # Find shared backlinks (potential indirect connections)
        shared_backlinks = set()
        for file_key in concept1_files:
            shared_backlinks.update(self.loader.backlink_graph.get(file_key, set()))
        for file_key in concept2_files:
            shared_backlinks.update(self.loader.backlink_graph.get(file_key, set()))
        
        if shared_backlinks:
            context += f"### Indirect Connections ({len(shared_backlinks)} shared contexts)\n\n"
            for link in sorted(shared_backlinks)[:10]:
                context += f"- [[{link}]]\n"
        
        return context


def main():
    parser = argparse.ArgumentParser(
        description="Load Obsidian vault context for session initialization"
    )
    parser.add_argument(
        '--vault-path',
        type=Path,
        default=None,
        help='Path to Obsidian vault (default: ~/Documents/Obsidian/Vault)'
    )
    parser.add_argument(
        'command',
        nargs='?',
        choices=['my-world', 'today', 'close', 'challenge', 'connect'],
        help='Obsidian slash command to execute'
    )
    parser.add_argument(
        'args',
        nargs='*',
        help='Command arguments (e.g., topic for /close, concepts for /connect)'
    )
    
    args = parser.parse_args()
    
    try:
        commands = ObsidianCommands(args.vault_path)
        
        if args.command == 'my-world':
            result = commands.my_world()
        elif args.command == 'today':
            result = commands.today()
        elif args.command == 'close':
            if not args.args:
                print("Error: /close requires a topic argument", file=sys.stderr)
                sys.exit(1)
            result = commands.close(args.args[0])
        elif args.command == 'challenge':
            if not args.args:
                print("Error: /challenge requires a query argument", file=sys.stderr)
                sys.exit(1)
            result = commands.challenge(args.args[0])
        elif args.command == 'connect':
            if len(args.args) < 2:
                print("Error: /connect requires two concept arguments", file=sys.stderr)
                sys.exit(1)
            result = commands.connect(args.args[0], args.args[1])
        else:
            # Default: show full context
            result = commands.my_world()
        
        print(result)
    
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Unexpected error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()