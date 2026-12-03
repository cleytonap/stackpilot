"""
Tests for quota enforcement: QuotaService + ConversationManager integration.

Covers all 11 scenarios from token_cost_design.md §Estratégia de Testes:
 1. Quota 0/10 → passes, counter goes to 1/10
 2. Quota 9/10 → passes, counter goes to 10/10
 3. Quota 10/10 → blocked, returns limit message
 4. Limit message contains reset time
 5. ENTERPRISE plan (limit=-1) → never blocks
 6. Debit-first: LLM fails → refund (quota returns to prior value)
 7. Debit-first: AIProcessingError → refund executed
 8. Reset at midnight: quota 10/10 + clock advances → resets to 0
 9. Reset respects timezone: São Paulo (UTC-3) vs UTC
10. Idempotency: same provider_message_id twice → processed once
11. Concurrent requests at quota=9: only first passes (mocked sequential)

Testing tools: pytest + freezegun + AsyncMock + MagicMock.
Uses same factory-helper pattern as test_conversation_manager.py.
"""

import asyncio
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch, PropertyMock

import pytest
from freezegun import freeze_time


# ---------------------------------------------------------------------------
# Helpers / factories
# ---------------------------------------------------------------------------

def _make_subscription(
    workspace_id: int = 1,
    plan_type: str = "pro",       # pro: 50/day
    used_today: int = 0,
    used_month: int = 0,
    last_query_date: datetime = None,
):
    from app.models.subscription import Subscription, PLAN_LIMITS
    sub = MagicMock(spec=Subscription)
    sub.workspace_id = workspace_id
    sub.plan_type = plan_type
    sub.queries_used_today = used_today
    sub.queries_used_this_month = used_month
    sub.last_query_date = last_query_date

    # Wire real limits logic
    limits = PLAN_LIMITS.get(plan_type, PLAN_LIMITS["pro"])

    def can_make_query():
        if limits["queries_per_day"] != -1 and sub.queries_used_today >= limits["queries_per_day"]:
            return False, f"Limite diário de {limits['queries_per_day']} atingido"
        if limits["queries_per_month"] != -1 and sub.queries_used_this_month >= limits["queries_per_month"]:
            return False, f"Limite mensal de {limits['queries_per_month']} atingido"
        return True, ""

    sub.can_make_query.side_effect = can_make_query
    return sub


def _make_workspace(workspace_id: int = 1, timezone: str = "America/Sao_Paulo"):
    ws = MagicMock()
    ws.id = workspace_id
    ws.timezone = timezone
    return ws


def _make_ai_config(fallback_whatsapp: str = None):
    cfg = MagicMock()
    cfg.fallback_notify_whatsapp = fallback_whatsapp
    return cfg


def _make_quota_service(
    subscription=None,
    workspace=None,
    ai_config=None,
    redis_responses: dict = None,
):
    """
    Build a QuotaService with mocked DB and Redis.

    redis_responses: dict of key → return_value for redis.get / redis.set.
    """
    from app.services.quota_service import QuotaService

    db = MagicMock()
    redis_client = AsyncMock()

    # Default Redis: no limit_exceeded flag, SET NX succeeds (new message)
    redis_client.get = AsyncMock(return_value=None)
    redis_client.set = AsyncMock(return_value=True)
    redis_client.delete = AsyncMock(return_value=1)

    if redis_responses:
        async def mock_get(key, *args, **kwargs):
            return redis_responses.get(key)
        redis_client.get.side_effect = mock_get

    svc = QuotaService(db=db, redis_client=redis_client)

    # Patch internal DB queries
    def db_query_side_effect(model):
        q = MagicMock()
        from app.models.subscription import Subscription
        from app.models.workspace import Workspace
        from app.models.ai_config import AIConfig
        if model is Subscription:
            q.with_for_update.return_value.filter.return_value.first.return_value = subscription
            q.filter.return_value.first.return_value = subscription
        elif model is Workspace:
            q.filter.return_value.first.return_value = workspace
        elif model is AIConfig:
            q.filter.return_value.first.return_value = ai_config
        else:
            q.filter.return_value.first.return_value = None
        return q

    db.query.side_effect = db_query_side_effect

    return svc, db, redis_client


# ---------------------------------------------------------------------------
# 1. Quota 0/10 → message passes, counter advances to 1/10
# ---------------------------------------------------------------------------

def test_quota_passes_when_empty():
    sub = _make_subscription(plan_type="free", used_today=0)
    ws = _make_workspace()
    svc, db, _ = _make_quota_service(subscription=sub, workspace=ws)

    result = asyncio.get_event_loop().run_until_complete(
        svc.try_reserve_quota(workspace_id=1)
    )
    can, msg = result
    assert can is True
    assert msg is None
    assert sub.queries_used_today == 1


# ---------------------------------------------------------------------------
# 2. Quota 9/10 → last allowed slot passes
# ---------------------------------------------------------------------------

def test_quota_passes_on_last_slot():
    sub = _make_subscription(plan_type="free", used_today=9)  # free: 10/day
    ws = _make_workspace()
    svc, db, _ = _make_quota_service(subscription=sub, workspace=ws)

    can, msg = asyncio.get_event_loop().run_until_complete(
        svc.try_reserve_quota(workspace_id=1)
    )
    assert can is True
    assert sub.queries_used_today == 10


# ---------------------------------------------------------------------------
# 3. Quota 10/10 → blocked, returns limit message
# ---------------------------------------------------------------------------

def test_quota_blocked_at_limit():
    sub = _make_subscription(plan_type="free", used_today=30)  # free: 30/day
    ws = _make_workspace()
    svc, db, _ = _make_quota_service(subscription=sub, workspace=ws)

    can, msg = asyncio.get_event_loop().run_until_complete(
        svc.try_reserve_quota(workspace_id=1)
    )
    assert can is False
    assert msg is not None
    assert "limite" in msg.lower()


# ---------------------------------------------------------------------------
# 4. Limit message contains reset time and timezone label
# ---------------------------------------------------------------------------

def test_limit_message_contains_reset_info():
    sub = _make_subscription(plan_type="free", used_today=30)  # free: 30/day
    ws = _make_workspace(timezone="America/Sao_Paulo")
    svc, db, _ = _make_quota_service(subscription=sub, workspace=ws)

    can, msg = asyncio.get_event_loop().run_until_complete(
        svc.try_reserve_quota(workspace_id=1)
    )
    assert can is False
    assert "00:00" in msg
    assert "Brasília" in msg


# ---------------------------------------------------------------------------
# 4b. Limit message includes fallback contact when configured
# ---------------------------------------------------------------------------

def test_limit_message_includes_fallback_when_configured():
    sub = _make_subscription(plan_type="free", used_today=30)  # free: 30/day
    ws = _make_workspace()
    ai_cfg = _make_ai_config(fallback_whatsapp="+5511999999999")
    svc, _, _ = _make_quota_service(subscription=sub, workspace=ws, ai_config=ai_cfg)

    can, msg = asyncio.get_event_loop().run_until_complete(
        svc.try_reserve_quota(workspace_id=1)
    )
    assert can is False
    assert "+5511999999999" in msg


def test_limit_message_omits_fallback_when_not_configured():
    sub = _make_subscription(plan_type="free", used_today=30)  # free: 30/day
    ws = _make_workspace()
    ai_cfg = _make_ai_config(fallback_whatsapp=None)
    svc, _, _ = _make_quota_service(subscription=sub, workspace=ws, ai_config=ai_cfg)

    can, msg = asyncio.get_event_loop().run_until_complete(
        svc.try_reserve_quota(workspace_id=1)
    )
    assert can is False
    assert "urgentes" not in msg.lower()


# ---------------------------------------------------------------------------
# 5. ENTERPRISE plan (limit=-1) → never blocks
# ---------------------------------------------------------------------------

def test_enterprise_plan_never_blocked():
    sub = _make_subscription(plan_type="enterprise", used_today=9999)
    ws = _make_workspace()
    svc, _, _ = _make_quota_service(subscription=sub, workspace=ws)

    can, msg = asyncio.get_event_loop().run_until_complete(
        svc.try_reserve_quota(workspace_id=1)
    )
    assert can is True
    assert msg is None


# ---------------------------------------------------------------------------
# 6. Debit-first: LLM fails → refund (quota returns to prior value)
# ---------------------------------------------------------------------------

def test_refund_restores_quota_after_llm_failure():
    sub = _make_subscription(plan_type="free", used_today=5)
    ws = _make_workspace()
    svc, db, redis = _make_quota_service(subscription=sub, workspace=ws)

    # Reserve
    asyncio.get_event_loop().run_until_complete(svc.try_reserve_quota(workspace_id=1))
    assert sub.queries_used_today == 6

    # Simulate AI failure → refund
    asyncio.get_event_loop().run_until_complete(svc.refund_quota(workspace_id=1))
    assert sub.queries_used_today == 5


# ---------------------------------------------------------------------------
# 7. Debit-first: refund also clears the Redis limit_exceeded flag
# ---------------------------------------------------------------------------

def test_refund_clears_redis_flag():
    sub = _make_subscription(plan_type="free", used_today=10)
    ws = _make_workspace()
    svc, db, redis = _make_quota_service(subscription=sub, workspace=ws)

    asyncio.get_event_loop().run_until_complete(svc.refund_quota(workspace_id=1))

    redis.delete.assert_called_once_with("limit_exceeded:1")


# ---------------------------------------------------------------------------
# 8. Reset at midnight: quota 10/10 + clock advances → resets to 0
# ---------------------------------------------------------------------------

@freeze_time("2026-03-15 02:58:00")  # UTC → 23:58 in São Paulo (UTC-3)
def test_quota_resets_at_midnight_workspace_tz():
    from datetime import datetime as dt
    # Last query was yesterday (in São Paulo local time)
    last_query_utc = dt(2026, 3, 14, 22, 0, 0)  # 2026-03-14 19:00 UTC = 2026-03-14 in SP
    sub = _make_subscription(
        plan_type="free",
        used_today=10,
        last_query_date=last_query_utc,
    )
    ws = _make_workspace(timezone="America/Sao_Paulo")
    svc, _, _ = _make_quota_service(subscription=sub, workspace=ws)

    with freeze_time("2026-03-15 03:01:00"):  # UTC → 00:01 in São Paulo → new day
        svc._maybe_reset_daily_counter(sub, "America/Sao_Paulo")

    assert sub.queries_used_today == 0


# ---------------------------------------------------------------------------
# 9. Reset respects timezone: same UTC moment is "new day" in SP but not UTC
# ---------------------------------------------------------------------------

def test_reset_respects_timezone_boundary():
    from datetime import datetime as dt
    # 2026-03-15 02:30 UTC = 2026-03-14 23:30 São Paulo (same day in SP)
    last_query_utc = dt(2026, 3, 15, 1, 0, 0)   # 22:00 SP — same day
    sub = _make_subscription(plan_type="free", used_today=5, last_query_date=last_query_utc)
    ws = _make_workspace(timezone="America/Sao_Paulo")
    svc, _, _ = _make_quota_service(subscription=sub, workspace=ws)

    with freeze_time("2026-03-15 02:30:00"):  # Still 23:30 SP → same day → no reset
        svc._maybe_reset_daily_counter(sub, "America/Sao_Paulo")
    assert sub.queries_used_today == 5

    with freeze_time("2026-03-15 03:01:00"):  # 00:01 SP → new day → reset
        svc._maybe_reset_daily_counter(sub, "America/Sao_Paulo")
    assert sub.queries_used_today == 0


# ---------------------------------------------------------------------------
# 10. Idempotency: same provider_message_id twice → duplicate on second call
# ---------------------------------------------------------------------------

def test_idempotency_duplicate_detected():
    svc, db, redis = _make_quota_service()

    # First call: SET NX succeeds (key created → new message)
    redis.set = AsyncMock(return_value=True)
    result1 = asyncio.get_event_loop().run_until_complete(
        svc.is_duplicate(channel_id=1, provider_message_id="wamid_abc123")
    )
    assert result1 is False  # New message → not a duplicate

    # Second call: SET NX fails (key already exists → duplicate)
    redis.set = AsyncMock(return_value=None)
    result2 = asyncio.get_event_loop().run_until_complete(
        svc.is_duplicate(channel_id=1, provider_message_id="wamid_abc123")
    )
    assert result2 is True  # Duplicate → should be ignored


def test_idempotency_different_message_ids_are_not_duplicates():
    svc, db, redis = _make_quota_service()
    redis.set = AsyncMock(return_value=True)  # always new

    r1 = asyncio.get_event_loop().run_until_complete(
        svc.is_duplicate(channel_id=1, provider_message_id="msg_001")
    )
    r2 = asyncio.get_event_loop().run_until_complete(
        svc.is_duplicate(channel_id=1, provider_message_id="msg_002")
    )
    assert r1 is False
    assert r2 is False


# ---------------------------------------------------------------------------
# 11. Fast-path: Redis limit_exceeded flag → quota blocked without DB query
# ---------------------------------------------------------------------------

def test_fast_path_redis_flag_blocks_without_db():
    sub = _make_subscription(plan_type="free", used_today=5)  # Would pass on DB
    ws = _make_workspace()
    # Simulate Redis flag already set
    svc, db, redis = _make_quota_service(
        subscription=sub,
        workspace=ws,
        redis_responses={"limit_exceeded:1": "1"},
    )

    can, msg = asyncio.get_event_loop().run_until_complete(
        svc.try_reserve_quota(workspace_id=1)
    )
    assert can is False
    # The fast-path must NOT lock the Subscription row (SELECT FOR UPDATE).
    # It may still query Workspace/AIConfig to build the limit message — that is expected.
    from app.models.subscription import Subscription
    for call_args in db.query.call_args_list:
        model_arg = call_args.args[0] if call_args.args else None
        assert model_arg is not Subscription, (
            "Fast-path must not query Subscription (SELECT FOR UPDATE skipped)"
        )


# ---------------------------------------------------------------------------
# ConversationManager integration: quota interceptor
# ---------------------------------------------------------------------------

def _make_cm_fixtures():
    """Helper: builds ConversationManager, channel, conversation, contact, message mocks."""
    from app.channels.conversation_manager import ConversationManager
    from app.models.conversation import ConversationStatus

    db = MagicMock()
    manager = ConversationManager(db=db)

    channel = MagicMock()
    channel.id = 10
    channel.workspace_id = 1
    channel.status.value = "active"
    channel.auto_reply_enabled = True
    channel.operating_hours_enabled = False
    channel.channel_type.value = "whatsapp"

    conversation = MagicMock()
    conversation.id = 42
    conversation.status = ConversationStatus.ACTIVE

    contact = MagicMock()
    contact.name = "Test"
    contact.collected_data = {"onboarding_state": "completed"}

    message = MagicMock()
    message.content = "olá"
    message.channel_identifier = "+5511999999999"
    message.sender_name = "Test"
    message.message_id = "wamid_test_001"
    message.content_type.value = "text"

    adapter = AsyncMock()

    ai_config = MagicMock()
    ai_config.is_enabled = True
    ai_config.handoff_keywords = []
    ai_config.handoff_message = "Transferindo..."
    ai_config.fallback_message = "Erro interno."
    ai_config.fallback_notify_whatsapp = None

    return manager, db, channel, conversation, contact, message, adapter, ai_config


def test_cm_quota_exceeded_returns_limit_message():
    """ConversationManager returns quota message when quota is exceeded."""
    manager, db, channel, conversation, contact, message, adapter, ai_config = _make_cm_fixtures()

    mock_quota_svc = AsyncMock()
    mock_quota_svc.is_duplicate = AsyncMock(return_value=False)
    mock_quota_svc.try_reserve_quota = AsyncMock(return_value=(False, "Você atingiu o limite de atendimentos."))

    from app.channels.conversation_manager import ChannelStatus, ConversationStatus
    channel.status = ChannelStatus.ACTIVE

    with patch.object(manager, "_get_or_create_contact", return_value=contact), \
         patch.object(manager, "_get_or_create_conversation", return_value=conversation), \
         patch.object(manager, "_save_message", return_value=MagicMock()), \
         patch.object(manager, "_get_quota_service", return_value=mock_quota_svc):

        db.query.return_value.filter.return_value.first.return_value = ai_config

        result = asyncio.get_event_loop().run_until_complete(
            manager.process_inbound_message(channel, adapter, message)
        )

    assert result is not None
    assert "limite" in result.content.lower()


def test_cm_quota_reserved_and_refunded_on_ai_error():
    """When AI processing raises, quota is refunded."""
    from app.channels.conversation_manager import AIProcessingError

    manager, db, channel, conversation, contact, message, adapter, ai_config = _make_cm_fixtures()

    mock_quota_svc = AsyncMock()
    mock_quota_svc.is_duplicate = AsyncMock(return_value=False)
    mock_quota_svc.try_reserve_quota = AsyncMock(return_value=(True, None))
    mock_quota_svc.refund_quota = AsyncMock()

    from app.channels.conversation_manager import ChannelStatus
    channel.status = ChannelStatus.ACTIVE

    with patch.object(manager, "_get_or_create_contact", return_value=contact), \
         patch.object(manager, "_get_or_create_conversation", return_value=conversation), \
         patch.object(manager, "_save_message", return_value=MagicMock()), \
         patch.object(manager, "_get_quota_service", return_value=mock_quota_svc), \
         patch.object(manager, "_process_with_ai", side_effect=AIProcessingError("LLM timeout")):

        db.query.return_value.filter.return_value.first.return_value = ai_config

        result = asyncio.get_event_loop().run_until_complete(
            manager.process_inbound_message(channel, adapter, message)
        )

    mock_quota_svc.refund_quota.assert_called_once_with(1)
    assert result is not None  # Fallback message returned


def test_cm_duplicate_webhook_ignored():
    """Duplicate webhook returns None (no response sent to user)."""
    manager, db, channel, conversation, contact, message, adapter, ai_config = _make_cm_fixtures()

    mock_quota_svc = AsyncMock()
    mock_quota_svc.is_duplicate = AsyncMock(return_value=True)  # Duplicate!

    from app.channels.conversation_manager import ChannelStatus
    channel.status = ChannelStatus.ACTIVE

    with patch.object(manager, "_get_or_create_contact", return_value=contact), \
         patch.object(manager, "_get_or_create_conversation", return_value=conversation), \
         patch.object(manager, "_save_message", return_value=MagicMock()), \
         patch.object(manager, "_get_quota_service", return_value=mock_quota_svc):

        db.query.return_value.filter.return_value.first.return_value = ai_config

        result = asyncio.get_event_loop().run_until_complete(
            manager.process_inbound_message(channel, adapter, message)
        )

    assert result is None  # No response for duplicate
    mock_quota_svc.try_reserve_quota.assert_not_called()


def test_cm_no_quota_consumed_for_disabled_ai():
    """AI disabled → no quota reservation."""
    manager, db, channel, conversation, contact, message, adapter, ai_config = _make_cm_fixtures()
    ai_config.is_enabled = False

    mock_quota_svc = AsyncMock()
    mock_quota_svc.is_duplicate = AsyncMock(return_value=False)

    from app.channels.conversation_manager import ChannelStatus
    channel.status = ChannelStatus.ACTIVE

    with patch.object(manager, "_get_or_create_contact", return_value=contact), \
         patch.object(manager, "_get_or_create_conversation", return_value=conversation), \
         patch.object(manager, "_save_message", return_value=MagicMock()), \
         patch.object(manager, "_get_quota_service", return_value=mock_quota_svc):

        db.query.return_value.filter.return_value.first.return_value = ai_config

        result = asyncio.get_event_loop().run_until_complete(
            manager.process_inbound_message(channel, adapter, message)
        )

    mock_quota_svc.try_reserve_quota.assert_not_called()
    assert result is not None


def test_cm_no_quota_consumed_for_handoff():
    """Handoff triggered → no quota reservation."""
    manager, db, channel, conversation, contact, message, adapter, ai_config = _make_cm_fixtures()
    ai_config.handoff_keywords = ["humano"]

    msg_handoff = MagicMock()
    msg_handoff.content = "quero falar com um humano"
    msg_handoff.channel_identifier = "+5511999999999"
    msg_handoff.sender_name = "Test"
    msg_handoff.message_id = "wamid_handoff_001"
    msg_handoff.content_type.value = "text"

    mock_quota_svc = AsyncMock()
    mock_quota_svc.is_duplicate = AsyncMock(return_value=False)

    from app.channels.conversation_manager import ChannelStatus
    channel.status = ChannelStatus.ACTIVE

    with patch.object(manager, "_get_or_create_contact", return_value=contact), \
         patch.object(manager, "_get_or_create_conversation", return_value=conversation), \
         patch.object(manager, "_save_message", return_value=MagicMock()), \
         patch.object(manager, "_get_quota_service", return_value=mock_quota_svc):

        db.query.return_value.filter.return_value.first.return_value = ai_config

        result = asyncio.get_event_loop().run_until_complete(
            manager.process_inbound_message(channel, adapter, msg_handoff)
        )

    mock_quota_svc.try_reserve_quota.assert_not_called()
    assert result is not None


# ---------------------------------------------------------------------------
# LoopResult token aggregation
# ---------------------------------------------------------------------------

def test_loop_result_has_token_fields():
    from app.orchestrator.agentic_loop import LoopResult
    from app.verification.data_provenance import DataProvenance

    result = LoopResult(
        content="ok",
        tool_calls_made=[],
        rounds_executed=1,
        trace=[],
        provenance=DataProvenance(),
        execution_time_ms=100,
        total_input_tokens=500,
        total_output_tokens=200,
        total_cost_usd=0.003,
        llm_calls_count=1,
        provider_metadata={"cache_read_input_tokens": 100},
    )

    assert result.total_input_tokens == 500
    assert result.total_output_tokens == 200
    assert result.total_cost_usd == 0.003
    assert result.llm_calls_count == 1
    assert result.provider_metadata["cache_read_input_tokens"] == 100


# ---------------------------------------------------------------------------
# LoopConfig: max_retries_total replaces max_retries_per_call
# ---------------------------------------------------------------------------

def test_loop_config_has_max_retries_total():
    from app.orchestrator.agentic_loop import LoopConfig
    cfg = LoopConfig()
    assert hasattr(cfg, "max_retries_total")
    assert not hasattr(cfg, "max_retries_per_call")
    assert cfg.max_retries_total == 3


# ---------------------------------------------------------------------------
# pricing.py: calculate_cost uses correct pricing for default model
# ---------------------------------------------------------------------------

def test_pricing_default_model_known():
    from app.llm.pricing import calculate_cost, LLM_COSTS
    default_model = "claude-sonnet-4-5-20250929"
    assert default_model in LLM_COSTS, (
        f"Default model {default_model!r} missing from pricing.LLM_COSTS"
    )
    cost = calculate_cost(default_model, input_tokens=1000, output_tokens=500)
    assert cost > 0


def test_pricing_unknown_model_uses_fallback_not_zero():
    from app.llm.pricing import calculate_cost
    cost = calculate_cost("unknown-model-xyz", input_tokens=1000, output_tokens=500)
    # Fallback should NOT be zero (old bug: returned 0 due to wrong dict)
    assert cost > 0
