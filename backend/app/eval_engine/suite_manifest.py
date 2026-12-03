"""
Suite Manifest — Parser for .suite.yaml sidecar configuration files.

Each test suite (.jsonl) can have a companion .suite.yaml that declares
the prerequisites needed to run the suite (credentials, etc.).

Usage:
    manifest = SuiteManifest.load("evals/suites/core_sandbox.jsonl")
    print(manifest.credentials)  # ["asaas"]
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

logger = logging.getLogger(__name__)


@dataclass
class SuiteManifest:
    """
    Parsed representation of a .suite.yaml file.

    Attributes:
        description: Human-readable description of the suite.
        credentials: List of provider names required (empty list = no credentials).
        raw: The raw parsed YAML dict for future extensibility.
        source_path: Path to the .suite.yaml file (None if no file found).
    """

    description: str = ""
    credentials: List[str] = field(default_factory=list)
    user: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict)
    source_path: Optional[str] = None

    @classmethod
    def load(cls, suite_jsonl_path: str) -> "SuiteManifest":
        """
        Load the manifest for a given test suite JSONL file.

        Looks for a companion .suite.yaml next to the .jsonl file.
        If no companion file exists, returns an empty manifest (backward-compatible).

        Args:
            suite_jsonl_path: Path to the .jsonl test suite file.

        Returns:
            Parsed SuiteManifest.
        """
        jsonl_path = Path(suite_jsonl_path)
        yaml_path = jsonl_path.with_suffix(".suite.yaml")

        if not yaml_path.exists():
            logger.info(
                f"[SuiteManifest] No .suite.yaml found for {jsonl_path.name} — "
                "assuming no prerequisites"
            )
            return cls()

        with open(yaml_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}

        prerequisites = data.get("prerequisites", {})
        credentials = prerequisites.get("credentials", [])

        # Normalize: ensure credentials is always a list
        if credentials is None:
            credentials = []

        manifest = cls(
            description=data.get("description", ""),
            credentials=credentials,
            user=data.get("user"),
            raw=data,
            source_path=str(yaml_path),
        )

        logger.info(
            f"[SuiteManifest] Loaded {yaml_path.name}: "
            f"credentials={manifest.credentials}"
        )

        return manifest

    @property
    def has_prerequisites(self) -> bool:
        """Whether this manifest declares any prerequisites."""
        return len(self.credentials) > 0
