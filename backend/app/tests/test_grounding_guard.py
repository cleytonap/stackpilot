"""
Tests for GroundingGuard L1.

Covers:
- MONETARY_RE: matches R$, BRL, "reais/real"; does NOT match pure numeric
- GroundingGuard.check: off mode, no monetary, monetary+no tool, monetary+failed tool, monetary+success tool
- GroundingGuard.enforce: log mode (no block), reprompt mode (returns reprompt sentinel)
- QueryOrchestrator integration: log mode passes, reprompt mode re-runs loop
"""

import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from app.verification.grounding_guard import (
    FALLBACK_MESSAGE,
    MONETARY_RE,
    REPROMPT_INSTRUCTION,
    GroundingGuard,
    GroundingResult,
)
from app.verification.data_provenance import DataProvenance, DataSource, SourceType


# ─── Helpers ────────────────────────────────────────────────────


def _make_provenance(
    *,
    source_type: SourceType = SourceType.API_RESPONSE,
    success: bool = True,
    provider: str = "asaas",
) -> DataProvenance:
    prov = DataProvenance()
    prov.sources.append(
        DataSource(
            source_type=source_type,
            provider=provider,
            action="get_balance",
            timestamp=datetime.utcnow(),
            success=success,
        )
    )
    return prov


def _empty_provenance() -> DataProvenance:
    return DataProvenance()


# ─── MONETARY_RE ────────────────────────────────────────────────


class TestMonetaryRegex:

    def test_matches_r_dollar(self):
        assert MONETARY_RE.findall("Saldo R$1.500,00") == ["R$1.500,00"]

    def test_matches_r_dollar_with_space(self):
        assert MONETARY_RE.findall("Total: R$ 200") == ["R$ 200"]

    def test_matches_brl(self):
        assert MONETARY_RE.findall("BRL 1500") == ["BRL 1500"]

    def test_matches_reais(self):
        assert MONETARY_RE.findall("você tem 500 reais disponíveis") == ["500 reais"]

    def test_matches_real(self):
        assert MONETARY_RE.findall("custa 1 real") == ["1 real"]

    def test_no_match_pure_number(self):
        """Pure numeric without symbol/term — should NOT match."""
        assert MONETARY_RE.findall("id: 500,00") == []
        assert MONETARY_RE.findall("versão v1.500") == []

    def test_no_match_empty(self):
        assert MONETARY_RE.findall("") == []

    def test_no_match_text_only(self):
        assert MONETARY_RE.findall("O saldo está disponível.") == []

    def test_case_insensitive_reais(self):
        assert MONETARY_RE.findall("200 REAIS") != []


# ─── GroundingGuard.check ───────────────────────────────────────


class TestGroundingGuardCheck:

    def test_off_mode_always_pass(self):
        guard = GroundingGuard(enforcement="off")
        prov = _empty_provenance()
        result = guard.check("Saldo R$1.500,00", prov)
        assert result.passed is True

    def test_no_monetary_values_pass(self):
        guard = GroundingGuard(enforcement="reprompt")
        prov = _empty_provenance()
        result = guard.check("Olá! Como posso ajudar?", prov)
        assert result.passed is True

    def test_monetary_without_any_tool_fail(self):
        guard = GroundingGuard(enforcement="reprompt")
        prov = _empty_provenance()
        result = guard.check("Seu saldo é R$1.500,00", prov)
        assert result.passed is False
        assert result.reason == "monetary_without_successful_tool"
        assert "R$1.500,00" in result.monetary_values

    def test_monetary_with_failed_tool_fail(self):
        """A failed API source does not count as grounding."""
        guard = GroundingGuard(enforcement="reprompt")
        prov = _make_provenance(source_type=SourceType.API_RESPONSE, success=False)
        result = guard.check("Saldo: R$ 500", prov)
        assert result.passed is False

    def test_monetary_with_llm_inference_source_fail(self):
        """LLM_INFERENCE source does not satisfy grounding."""
        guard = GroundingGuard(enforcement="reprompt")
        prov = _make_provenance(source_type=SourceType.LLM_INFERENCE, success=True)
        result = guard.check("Saldo: R$ 500", prov)
        assert result.passed is False

    def test_monetary_with_successful_api_pass(self):
        guard = GroundingGuard(enforcement="reprompt")
        prov = _make_provenance(source_type=SourceType.API_RESPONSE, success=True)
        result = guard.check("Seu saldo é R$1.500,00", prov)
        assert result.passed is True

    def test_log_mode_fail_still_returns_fail_result(self):
        """check() returns FAIL even in log mode — enforce() decides not to block."""
        guard = GroundingGuard(enforcement="log")
        prov = _empty_provenance()
        result = guard.check("Saldo R$100", prov)
        assert result.passed is False


# ─── GroundingGuard.enforce ─────────────────────────────────────


class TestGroundingGuardEnforce:

    def test_log_mode_returns_draft_on_fail(self):
        guard = GroundingGuard(enforcement="log")
        prov = _empty_provenance()
        draft = "Saldo R$1.500,00"
        assert guard.enforce(draft, prov) == draft

    def test_log_mode_returns_draft_on_pass(self):
        guard = GroundingGuard(enforcement="log")
        prov = _make_provenance()
        draft = "Seu saldo é R$1.500,00"
        assert guard.enforce(draft, prov) == draft

    def test_reprompt_mode_returns_reprompt_on_fail(self):
        guard = GroundingGuard(enforcement="reprompt")
        prov = _empty_provenance()
        result = guard.enforce("Saldo R$1.500,00", prov)
        assert result == REPROMPT_INSTRUCTION

    def test_reprompt_mode_returns_draft_on_pass(self):
        guard = GroundingGuard(enforcement="reprompt")
        prov = _make_provenance()
        draft = "Seu saldo é R$1.500,00"
        assert guard.enforce(draft, prov) == draft

    def test_off_mode_returns_draft_always(self):
        guard = GroundingGuard(enforcement="off")
        prov = _empty_provenance()
        assert guard.enforce("R$9.999,99", prov) == "R$9.999,99"


# ─── QueryOrchestrator integration ──────────────────────────────


def _make_loop_result(content: str, has_successful_tool: bool = False):
    from app.verification.data_provenance import DataProvenance, DataSource, SourceType

    result = MagicMock()
    result.content = content
    result.provenance = DataProvenance()
    result.trace = []
    result.tool_calls_made = []
    result.rounds_executed = 1
    result.terminated_reason = "natural"
    result.is_failed = False
    result.total_input_tokens = 10
    result.total_output_tokens = 5
    result.total_cost_usd = 0.0
    result.llm_calls_count = 1
    result.provider_metadata = {}

    if has_successful_tool:
        result.provenance.sources.append(
            DataSource(
                source_type=SourceType.API_RESPONSE,
                provider="asaas",
                action="get_balance",
                timestamp=datetime.utcnow(),
                success=True,
            )
        )
    return result


def _make_orchestrator(db, loop_run_side_effect):
    """Build a QueryOrchestrator with mocked agentic_loop and tool_executor."""
    from app.orchestrator.query_orchestrator import QueryOrchestrator

    llm = MagicMock()
    llm.provider_name = "openai"
    llm.model = "test"
    registry = MagicMock()
    registry.list_agents.return_value = []

    orchestrator = QueryOrchestrator(llm_provider=llm, agent_registry=registry, db=db)
    orchestrator.agentic_loop = MagicMock()
    orchestrator.agentic_loop.run = AsyncMock(side_effect=loop_run_side_effect)
    orchestrator.tool_executor = MagicMock()
    orchestrator.tool_executor.set_user_query = MagicMock()
    orchestrator.tool_executor.set_conversation = MagicMock()
    return orchestrator


class TestQueryOrchestratorGrounding:
    """Integration tests for GroundingGuard in the orchestrator pipeline."""

    @pytest.mark.asyncio
    async def test_log_mode_does_not_block_on_fail(self, db):
        """In log mode, hallucination detected but response still returns."""
        orchestrator = _make_orchestrator(
            db,
            loop_run_side_effect=[_make_loop_result("Saldo R$1.500,00", has_successful_tool=False)],
        )
        user = MagicMock(id=1)

        with patch("app.orchestrator.query_orchestrator.settings") as mock_settings:
            mock_settings.GROUNDING_ENFORCEMENT = "log"
            result = await orchestrator.process_query_verified(
                user=user,
                query="Qual meu saldo?",
            )

        assert "R$1.500,00" in result.content
        assert orchestrator.agentic_loop.run.call_count == 1

    @pytest.mark.asyncio
    async def test_reprompt_mode_reruns_loop_on_fail(self, db):
        """In reprompt mode, a failed grounding check triggers a second loop run."""
        corrected_response = "Não encontrei dados de saldo nas suas integrações."
        orchestrator = _make_orchestrator(
            db,
            loop_run_side_effect=[
                _make_loop_result("Saldo R$1.500,00", has_successful_tool=False),
                _make_loop_result(corrected_response, has_successful_tool=False),
            ],
        )
        user = MagicMock(id=1)

        with patch("app.orchestrator.query_orchestrator.settings") as mock_settings:
            mock_settings.GROUNDING_ENFORCEMENT = "reprompt"
            result = await orchestrator.process_query_verified(
                user=user,
                query="Qual meu saldo?",
            )

        assert orchestrator.agentic_loop.run.call_count == 2
        assert result.content == corrected_response

    @pytest.mark.asyncio
    async def test_reprompt_mode_returns_fallback_when_still_fails(self, db):
        """If reprompt still hallucinates, orchestrator returns a safe fallback message."""
        orchestrator = _make_orchestrator(
            db,
            loop_run_side_effect=[
                _make_loop_result("Saldo R$1.500,00", has_successful_tool=False),
                _make_loop_result("O valor é BRL 1500", has_successful_tool=False),
            ],
        )
        user = MagicMock(id=1)

        with patch("app.orchestrator.query_orchestrator.settings") as mock_settings:
            mock_settings.GROUNDING_ENFORCEMENT = "reprompt"
            result = await orchestrator.process_query_verified(
                user=user,
                query="Qual meu saldo?",
            )

        assert orchestrator.agentic_loop.run.call_count == 2
        assert result.content == FALLBACK_MESSAGE

    @pytest.mark.asyncio
    async def test_off_mode_skips_check(self, db):
        """In off mode, GroundingGuard is completely skipped."""
        orchestrator = _make_orchestrator(
            db,
            loop_run_side_effect=[_make_loop_result("Saldo R$999,00", has_successful_tool=False)],
        )
        user = MagicMock(id=1)

        with patch("app.orchestrator.query_orchestrator.settings") as mock_settings:
            mock_settings.GROUNDING_ENFORCEMENT = "off"
            result = await orchestrator.process_query_verified(
                user=user,
                query="Qual meu saldo?",
            )

        assert orchestrator.agentic_loop.run.call_count == 1
        assert "R$999,00" in result.content
