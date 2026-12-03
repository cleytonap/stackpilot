"""
PrerequisiteChecker — Fail-fast validation before running tests.

Validates that all prerequisites declared in the suite manifest can be
satisfied (e.g., required env vars exist) BEFORE any test case runs.

Usage:
    manifest = SuiteManifest.load("evals/suites/core_sandbox.jsonl")
    PrerequisiteChecker.validate(manifest, mode="sandbox")
    # Raises PrerequisiteError if validation fails
"""

import logging
import os
from dataclasses import dataclass, field
from typing import List

from app.eval_engine.suite_manifest import SuiteManifest

logger = logging.getLogger(__name__)


# Exit code for "skip" (TAP convention — test infrastructure not available)
EXIT_CODE_SKIP = 78


class PrerequisiteError(Exception):
    """Raised when prerequisites cannot be satisfied."""

    def __init__(self, message: str, missing_vars: List[str]):
        super().__init__(message)
        self.missing_vars = missing_vars


@dataclass
class CheckResult:
    """Result of a prerequisite check."""

    ok: bool
    missing_env_vars: List[str] = field(default_factory=list)
    resolved_keys: dict = field(default_factory=dict)  # provider -> env var value


class PrerequisiteChecker:
    """
    Validates suite prerequisites before test execution.

    Convention for env var naming: TEST_MASTER_KEY_{PROVIDER_UPPER}
    Example: provider "asaas" -> TEST_MASTER_KEY_ASAAS
    """

    ENV_VAR_PREFIX = "TEST_MASTER_KEY_"

    @classmethod
    def provider_to_env_var(cls, provider: str) -> str:
        """
        Convert a provider name to the expected env var name.

        Args:
            provider: Provider name (e.g., "asaas", "google_calendar").

        Returns:
            Env var name (e.g., "TEST_MASTER_KEY_ASAAS").
        """
        return f"{cls.ENV_VAR_PREFIX}{provider.upper()}"

    @classmethod
    def check(cls, manifest: SuiteManifest, mode: str) -> CheckResult:
        """
        Check if all prerequisites can be satisfied.

        In mock mode, all checks pass (dummy tokens are fine).
        In sandbox mode, validates that required env vars exist.

        Args:
            manifest: Parsed suite manifest.
            mode: Execution mode ("mock" or "sandbox").

        Returns:
            CheckResult with status and details.
        """
        if mode == "mock":
            return CheckResult(ok=True)

        if not manifest.credentials:
            return CheckResult(ok=True)

        missing = []
        resolved = {}

        for provider in manifest.credentials:
            env_var = cls.provider_to_env_var(provider)
            value = os.getenv(env_var)

            if value:
                resolved[provider] = value
            else:
                missing.append(env_var)

        return CheckResult(
            ok=len(missing) == 0,
            missing_env_vars=missing,
            resolved_keys=resolved,
        )

    @classmethod
    def validate(cls, manifest: SuiteManifest, mode: str) -> CheckResult:
        """
        Validate prerequisites and raise if unsatisfied.

        Args:
            manifest: Parsed suite manifest.
            mode: Execution mode ("mock" or "sandbox").

        Returns:
            CheckResult if all checks pass.

        Raises:
            PrerequisiteError: If any prerequisite cannot be satisfied.
        """
        result = cls.check(manifest, mode)

        if result.ok:
            if manifest.credentials:
                logger.info(
                    f"[PrerequisiteChecker] All prerequisites satisfied: "
                    f"{manifest.credentials}"
                )
            return result

        # Build detailed error message
        suite_name = manifest.source_path or "(unknown suite)"
        lines = [
            "",
            "PREREQUISITE CHECK FAILED",
            "",
            f"Suite: {suite_name}",
            f"Mode: {mode}",
            "",
            "Missing environment variables:",
        ]
        for var in result.missing_env_vars:
            # Extract provider from var name for context
            provider = var.replace(cls.ENV_VAR_PREFIX, "").lower()
            lines.append(f"  - {var} (required by: credentials.{provider})")

        lines.append("")
        lines.append("Add these to your .env file or CI secrets.")
        lines.append("Aborting — no tests were executed.")

        message = "\n".join(lines)
        logger.error(f"[PrerequisiteChecker] {message}")
        raise PrerequisiteError(message, result.missing_env_vars)
