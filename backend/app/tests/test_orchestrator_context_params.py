"""
Tests for QueryOrchestrator's optional knowledge_context and timezone parameters.

These tests verify that the new keyword-only params flow correctly from the
public API methods down into build_system_prompt(), and that existing callers
without these params continue to work unchanged.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from types import SimpleNamespace


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_user(user_id: int = 1):
    user = MagicMock()
    user.id = user_id
    user.current_workspace_id = 10
    return user


def _make_orchestrator(db=None):
    """Create a QueryOrchestrator with all external dependencies mocked."""
    from app.orchestrator.query_orchestrator import QueryOrchestrator

    llm = MagicMock()
    registry = MagicMock()
    registry.list_agents.return_value = []
    registry.get_agent.return_value = None
    db = db or MagicMock()

    return QueryOrchestrator(llm_provider=llm, agent_registry=registry, db=db)


# ---------------------------------------------------------------------------
# Backward compatibility
# ---------------------------------------------------------------------------


def test_process_query_verified_backward_compatible():
    """Calling without knowledge_context/timezone doesn't break."""
    orchestrator = _make_orchestrator()
    user = _make_user()

    # Mock the agentic loop to avoid real LLM calls
    loop_result = MagicMock()
    loop_result.content = "ok"
    loop_result.tool_calls_made = []
    loop_result.rounds_executed = 1
    loop_result.terminated_reason = "natural"
    loop_result.trace = []
    loop_result.provenance = MagicMock()
    loop_result.provenance.get_confidence_score.return_value = 1.0
    loop_result.provenance.has_unverified_data.return_value = False
    orchestrator.agentic_loop.run = AsyncMock(return_value=loop_result)

    # No credentials → empty providers → no tools
    orchestrator.db.query.return_value.filter.return_value.all.return_value = []

    import asyncio

    with patch("app.prompts.builder.build_system_prompt", return_value="prompt"):
        result = asyncio.get_event_loop().run_until_complete(
            orchestrator.process_query_verified(user, "olá")
        )

    assert result.content == "ok"


def test_process_query_backward_compatible():
    """process_query() without new params returns content string."""
    orchestrator = _make_orchestrator()
    user = _make_user()

    loop_result = MagicMock()
    loop_result.content = "resposta"
    loop_result.tool_calls_made = []
    loop_result.rounds_executed = 1
    loop_result.terminated_reason = "natural"
    loop_result.trace = []
    loop_result.provenance = MagicMock()
    loop_result.provenance.get_confidence_score.return_value = 1.0
    loop_result.provenance.has_unverified_data.return_value = False
    orchestrator.agentic_loop.run = AsyncMock(return_value=loop_result)
    orchestrator.db.query.return_value.filter.return_value.all.return_value = []

    import asyncio

    with patch("app.prompts.builder.build_system_prompt", return_value="prompt"):
        result = asyncio.get_event_loop().run_until_complete(
            orchestrator.process_query(user, "olá")
        )

    assert result == "resposta"


# ---------------------------------------------------------------------------
# knowledge_context flows into build_system_prompt
# ---------------------------------------------------------------------------


def test_knowledge_context_passed_to_build_system_prompt():
    """knowledge_context is forwarded to build_system_prompt()."""
    orchestrator = _make_orchestrator()
    user = _make_user()

    loop_result = MagicMock()
    loop_result.content = "ok"
    loop_result.tool_calls_made = []
    loop_result.rounds_executed = 1
    loop_result.terminated_reason = "natural"
    loop_result.trace = []
    loop_result.provenance = MagicMock()
    loop_result.provenance.get_confidence_score.return_value = 1.0
    loop_result.provenance.has_unverified_data.return_value = False
    orchestrator.agentic_loop.run = AsyncMock(return_value=loop_result)
    orchestrator.db.query.return_value.filter.return_value.all.return_value = []

    import asyncio

    with patch("app.prompts.builder.build_system_prompt", return_value="prompt") as mock_builder:
        asyncio.get_event_loop().run_until_complete(
            orchestrator.process_query_verified(
                user, "olá", knowledge_context="Horário: 8h às 18h."
            )
        )

    mock_builder.assert_called_once()
    _, kwargs = mock_builder.call_args
    assert kwargs.get("knowledge_context") == "Horário: 8h às 18h."


def test_knowledge_context_none_by_default():
    """Without knowledge_context param, build_system_prompt receives None."""
    orchestrator = _make_orchestrator()
    user = _make_user()

    loop_result = MagicMock()
    loop_result.content = "ok"
    loop_result.tool_calls_made = []
    loop_result.rounds_executed = 1
    loop_result.terminated_reason = "natural"
    loop_result.trace = []
    loop_result.provenance = MagicMock()
    loop_result.provenance.get_confidence_score.return_value = 1.0
    loop_result.provenance.has_unverified_data.return_value = False
    orchestrator.agentic_loop.run = AsyncMock(return_value=loop_result)
    orchestrator.db.query.return_value.filter.return_value.all.return_value = []

    import asyncio

    with patch("app.prompts.builder.build_system_prompt", return_value="prompt") as mock_builder:
        asyncio.get_event_loop().run_until_complete(
            orchestrator.process_query_verified(user, "olá")
        )

    _, kwargs = mock_builder.call_args
    assert kwargs.get("knowledge_context") is None


# ---------------------------------------------------------------------------
# timezone flows into build_system_prompt
# ---------------------------------------------------------------------------


def test_timezone_passed_to_build_system_prompt():
    """timezone is forwarded to build_system_prompt()."""
    orchestrator = _make_orchestrator()
    user = _make_user()

    loop_result = MagicMock()
    loop_result.content = "ok"
    loop_result.tool_calls_made = []
    loop_result.rounds_executed = 1
    loop_result.terminated_reason = "natural"
    loop_result.trace = []
    loop_result.provenance = MagicMock()
    loop_result.provenance.get_confidence_score.return_value = 1.0
    loop_result.provenance.has_unverified_data.return_value = False
    orchestrator.agentic_loop.run = AsyncMock(return_value=loop_result)
    orchestrator.db.query.return_value.filter.return_value.all.return_value = []

    import asyncio

    with patch("app.prompts.builder.build_system_prompt", return_value="prompt") as mock_builder:
        asyncio.get_event_loop().run_until_complete(
            orchestrator.process_query_verified(
                user, "olá", timezone="Europe/London"
            )
        )

    _, kwargs = mock_builder.call_args
    assert kwargs.get("timezone") == "Europe/London"


def test_timezone_none_by_default():
    """Without timezone param, build_system_prompt receives None."""
    orchestrator = _make_orchestrator()
    user = _make_user()

    loop_result = MagicMock()
    loop_result.content = "ok"
    loop_result.tool_calls_made = []
    loop_result.rounds_executed = 1
    loop_result.terminated_reason = "natural"
    loop_result.trace = []
    loop_result.provenance = MagicMock()
    loop_result.provenance.get_confidence_score.return_value = 1.0
    loop_result.provenance.has_unverified_data.return_value = False
    orchestrator.agentic_loop.run = AsyncMock(return_value=loop_result)
    orchestrator.db.query.return_value.filter.return_value.all.return_value = []

    import asyncio

    with patch("app.prompts.builder.build_system_prompt", return_value="prompt") as mock_builder:
        asyncio.get_event_loop().run_until_complete(
            orchestrator.process_query_verified(user, "olá")
        )

    _, kwargs = mock_builder.call_args
    assert kwargs.get("timezone") is None


# ---------------------------------------------------------------------------
# process_query() propagates params to process_query_verified()
# ---------------------------------------------------------------------------


def test_process_query_propagates_params():
    """process_query() forwards knowledge_context and timezone to process_query_verified()."""
    orchestrator = _make_orchestrator()
    user = _make_user()

    loop_result = MagicMock()
    loop_result.content = "ok"
    loop_result.tool_calls_made = []
    loop_result.rounds_executed = 1
    loop_result.terminated_reason = "natural"
    loop_result.trace = []
    loop_result.provenance = MagicMock()
    loop_result.provenance.get_confidence_score.return_value = 1.0
    loop_result.provenance.has_unverified_data.return_value = False
    orchestrator.agentic_loop.run = AsyncMock(return_value=loop_result)
    orchestrator.db.query.return_value.filter.return_value.all.return_value = []

    import asyncio

    captured_kwargs = {}

    async def fake_verified(u, q, history=None, *, knowledge_context=None, timezone=None):
        captured_kwargs["knowledge_context"] = knowledge_context
        captured_kwargs["timezone"] = timezone
        from app.orchestrator.verified_response import create_verified_response
        from app.verification.data_provenance import DataProvenance
        return create_verified_response("ok", DataProvenance(), [], 0, [])

    orchestrator.process_query_verified = fake_verified

    asyncio.get_event_loop().run_until_complete(
        orchestrator.process_query(
            user, "olá",
            knowledge_context="ctx",
            timezone="Asia/Shanghai",
        )
    )

    assert captured_kwargs["knowledge_context"] == "ctx"
    assert captured_kwargs["timezone"] == "Asia/Shanghai"


# ---------------------------------------------------------------------------
# Pending confirmation flow
# ---------------------------------------------------------------------------


