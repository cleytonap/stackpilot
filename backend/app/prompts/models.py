"""
Data models for the Prompt Registry.

Defines PromptVersion and PromptDefinition dataclasses used to represent
versioned prompt templates loaded from YAML files.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class PromptVersion:
    """A single version of a prompt template."""

    version_id: str
    content: str
    content_hash: str
    created_at: str = ""
    author: str = "unknown"
    change_note: str = ""

    def render(self, **kwargs) -> str:
        """Render the prompt template with variables."""
        if kwargs:
            return self.content.format(**kwargs)
        return self.content


@dataclass
class PromptDefinition:
    """A prompt with all its versions and a current_version pointer."""

    name: str
    description: str
    current_version: str
    variables: List[str]
    versions: Dict[str, PromptVersion]
    source_file: str = ""

    def get_current(self) -> PromptVersion:
        """Get the current active version."""
        return self.versions[self.current_version]

    def get_version(self, version_id: str) -> PromptVersion:
        """Get a specific version by ID."""
        if version_id not in self.versions:
            raise KeyError(
                f"Version '{version_id}' not found for prompt '{self.name}'. "
                f"Available: {list(self.versions.keys())}"
            )
        return self.versions[version_id]

    def list_versions(self) -> List[str]:
        """List all available version IDs."""
        return list(self.versions.keys())
