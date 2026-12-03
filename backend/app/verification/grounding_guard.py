"""
GroundingGuard — Level 1 hallucination detection for monetary values.

Checks if the LLM response contains monetary values without any successful
API tool call in the turn. Three enforcement modes: off, log, reprompt.
"""

import logging
import re
from dataclasses import dataclass, field
from typing import List, Literal, Optional

from app.verification.data_provenance import DataProvenance, SourceType

logger = logging.getLogger(__name__)

# Requires symbol (R$, BRL) or adjacent term (reais, real).
# Does NOT match pure numeric formats like "v1.500" or "id: 500,00".
MONETARY_RE = re.compile(
    r"""
    (?:R\$\s*|\bBRL\s*)\d[\d\.\,]*      # R$1.500,00 / BRL 1500
    |
    \d[\d\.\,]*\s*(?:reais|real)\b       # 1500 reais
    """,
    re.VERBOSE | re.IGNORECASE,
)

EnforcementMode = Literal["off", "log", "reprompt"]

REPROMPT_INSTRUCTION = (
    "Use apenas dados retornados pelas ferramentas disponíveis. "
    "Não cite valores monetários que não estejam nos resultados das ferramentas."
)

FALLBACK_MESSAGE = (
    "Não consegui obter os dados necessários para responder com precisão. "
    "Por favor, tente novamente em alguns instantes."
)


@dataclass
class GroundingResult:
    passed: bool
    reason: Optional[str] = None
    monetary_values: List[str] = field(default_factory=list)

    @classmethod
    def PASS(cls) -> "GroundingResult":
        return cls(passed=True)

    @classmethod
    def FAIL(cls, reason: str, values: List[str]) -> "GroundingResult":
        return cls(passed=False, reason=reason, monetary_values=values)


class GroundingGuard:
    """
    Verifies LLM response against provenance before returning to user.

    Level 1: checks presence of successful API tool call when response
    contains monetary values. Does not validate individual amounts.
    """

    def __init__(self, enforcement: EnforcementMode = "log"):
        self.enforcement = enforcement

    def check(self, draft: str, provenance: DataProvenance) -> GroundingResult:
        """
        Returns GroundingResult.PASS() or GroundingResult.FAIL(...).

        Always PASS when enforcement is 'off' (skip entirely).
        """
        if self.enforcement == "off":
            return GroundingResult.PASS()

        monetary_values = MONETARY_RE.findall(draft)
        if not monetary_values:
            return GroundingResult.PASS()

        successful_api_sources = [
            s for s in provenance.sources
            if s.source_type == SourceType.API_RESPONSE and s.success
        ]
        if not successful_api_sources:
            result = GroundingResult.FAIL(
                reason="monetary_without_successful_tool",
                values=monetary_values,
            )
            logger.warning(
                "[GroundingGuard] L1 FAIL — monetary values without successful tool call. "
                "values=%s enforcement=%s",
                monetary_values,
                self.enforcement,
            )
            return result

        return GroundingResult.PASS()

    def enforce(
        self,
        draft: str,
        provenance: DataProvenance,
    ) -> str:
        """
        Applies enforcement mode and returns the final response string.

        - off: returns draft unchanged
        - log: logs on FAIL, returns draft unchanged
        - reprompt: returns REPROMPT_INSTRUCTION on FAIL (caller handles re-run)
                    or FALLBACK_MESSAGE if called again after reprompt
        """
        result = self.check(draft, provenance)
        if result.passed:
            return draft

        if self.enforcement == "log":
            return draft

        # reprompt mode: signal to caller via sentinel
        return REPROMPT_INSTRUCTION
