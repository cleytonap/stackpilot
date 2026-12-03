"""
Prompt Registry - Loads and manages versioned prompt templates from YAML files.

Follows the singleton pattern established by app/agents/registry.py.

Usage:
    from app.prompts import get_prompt_registry

    registry = get_prompt_registry()
    system_prompt = registry.render("agent_system")
    info = registry.get_all_version_info()
"""

import hashlib
import logging
from pathlib import Path
from typing import Dict, Optional

import yaml

from app.prompts.models import PromptDefinition, PromptVersion

logger = logging.getLogger(__name__)

TEMPLATES_DIR = Path(__file__).parent / "templates"


class PromptRegistry:
    """
    Registry for versioned prompt templates.

    Loads YAML files from templates/ directory at initialization.
    Provides prompts by name with optional version override.
    """

    def __init__(self, templates_dir: Optional[Path] = None):
        self._prompts: Dict[str, PromptDefinition] = {}
        self._templates_dir = templates_dir or TEMPLATES_DIR
        self._load_all()

    def _load_all(self):
        """Load all YAML prompt files from the templates directory."""
        if not self._templates_dir.exists():
            logger.warning(
                f"[PromptRegistry] Templates directory not found: {self._templates_dir}"
            )
            return

        yaml_files = sorted(self._templates_dir.glob("*.yaml"))
        for yaml_file in yaml_files:
            try:
                self._load_file(yaml_file)
            except Exception as e:
                logger.error(f"[PromptRegistry] Failed to load {yaml_file.name}: {e}")
                raise

        logger.info(
            f"[PromptRegistry] Loaded {len(self._prompts)} prompts: "
            f"{', '.join(self._prompts.keys())}"
        )

    def _load_file(self, path: Path):
        """Load and validate a single YAML prompt file."""
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)

        name = data["name"]
        versions = {}

        for vid, vdata in data.get("versions", {}).items():
            content = vdata["content"]
            computed_hash = "sha256:" + hashlib.sha256(
                content.encode("utf-8")
            ).hexdigest()[:16]

            versions[str(vid)] = PromptVersion(
                version_id=str(vid),
                content=content,
                content_hash=computed_hash,
                created_at=str(vdata.get("created_at", "")),
                author=vdata.get("author", "unknown"),
                change_note=vdata.get("change_note", ""),
            )

        prompt_def = PromptDefinition(
            name=name,
            description=data.get("description", ""),
            current_version=str(data["current_version"]),
            variables=data.get("variables", []),
            versions=versions,
            source_file=str(path),
        )

        if prompt_def.current_version not in prompt_def.versions:
            raise ValueError(
                f"Prompt '{name}': current_version '{prompt_def.current_version}' "
                f"not found in versions {list(prompt_def.versions.keys())}"
            )

        self._prompts[name] = prompt_def

    def get(self, name: str) -> PromptDefinition:
        """Get a prompt definition by name."""
        if name not in self._prompts:
            raise KeyError(
                f"Prompt '{name}' not found. "
                f"Available: {list(self._prompts.keys())}"
            )
        return self._prompts[name]

    def render(
        self,
        name: str,
        version: Optional[str] = None,
        **kwargs,
    ) -> str:
        """
        Render a prompt template with the given variables.

        Args:
            name: Prompt name (e.g., "agent_system")
            version: Version ID (uses current_version if None)
            **kwargs: Template variables

        Returns:
            Rendered prompt string
        """
        prompt_def = self.get(name)
        if version:
            prompt_version = prompt_def.get_version(version)
        else:
            prompt_version = prompt_def.get_current()

        return prompt_version.render(**kwargs)

    def get_version_info(self, name: str) -> Dict[str, str]:
        """Get current version metadata for eval tracking."""
        prompt_def = self.get(name)
        current = prompt_def.get_current()
        return {
            "name": name,
            "version": current.version_id,
            "content_hash": current.content_hash,
        }

    def get_all_version_info(self) -> Dict[str, Dict[str, str]]:
        """Get version info for all prompts (for eval metadata)."""
        return {
            name: self.get_version_info(name)
            for name in self._prompts
        }

    def list_prompts(self) -> list:
        """List all registered prompt names."""
        return list(self._prompts.keys())


_registry_instance: Optional[PromptRegistry] = None


def get_prompt_registry() -> PromptRegistry:
    """Return singleton PromptRegistry instance."""
    global _registry_instance
    if _registry_instance is None:
        _registry_instance = PromptRegistry()
    return _registry_instance
