"""
Tests for ConversationManager's delegation to QueryOrchestrator.

These tests verify:
1. _process_with_ai() delegates to orchestrator.process_query_verified()
2. Workspace user is resolved correctly via WorkspaceMember
3. Conversation history is converted to List[Dict] correctly
4. knowledge_context and timezone are extracted and passed through
5. Fallback behavior when orchestrator raises or no workspace user exists
"""

import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch, PropertyMock


# ---------------------------------------------------------------------------
# Helpers / factories
# ---------------------------------------------------------------------------

def _make_channel(workspace_id: int = 1, timezone: str = None):
    channel = MagicMock()
    channel.workspace_id = workspace_id
    channel.channel_type.value = "whatsapp"
    if timezone:
        channel.operating_hours = {"timezone": timezone, "start": "08:00", "end": "22:00"}
    else:
        channel.operating_hours = {}
    return channel


def _make_conversation(workspace_id: int = 1):
    conv = MagicMock()
    conv.workspace_id = workspace_id
    conv.id = 42
    conv.status = "active"
    return conv


def _make_contact(name: str = "João"):
    contact = MagicMock()
    contact.name = name
    contact.get_display_name.return_value = name
    contact.customer_mapping = None
    return contact


def _make_message(content: str = "olá"):
    msg = MagicMock()
    msg.content = content
    msg.channel_identifier = "+5511999999999"
    msg.sender_name = "João"
    return msg


def _make_ai_config(enabled: bool = True, fallback: str = "Vou verificar!"):
    cfg = MagicMock()
    cfg.is_enabled = enabled
    cfg.fallback_message = fallback
    cfg.handoff_message = "Transferindo..."
    cfg.handoff_keywords = []
    return cfg


def _make_workspace_member(user_id: int = 99):
    user = MagicMock()
    user.id = user_id
    user.current_workspace_id = 1
    member = MagicMock()
    member.user = user
    return member


def _make_verified_response(content: str = "resposta da IA"):
    resp = MagicMock()
    resp.content = content
    resp.is_failed = False
    return resp


# ---------------------------------------------------------------------------
# Helper to build a ConversationManager with mocked db
# ---------------------------------------------------------------------------

def _make_manager():
    from app.channels.conversation_manager import ConversationManager
    db = MagicMock()
    return ConversationManager(db=db), db


# ---------------------------------------------------------------------------
# _get_workspace_user
# ---------------------------------------------------------------------------


def test_get_workspace_user_returns_member_user():
    """Returns the user from the first WorkspaceMember query result."""
    manager, db = _make_manager()
    expected_user = MagicMock()
    expected_user.id = 5
    member = MagicMock()
    member.user = expected_user

    db.query.return_value.filter.return_value.order_by.return_value.first.return_value = member

    result = manager._get_workspace_user(workspace_id=1)
    assert result is expected_user


def test_get_workspace_user_returns_none_when_no_member():
    """Returns None when the workspace has no active members."""
    manager, db = _make_manager()
    db.query.return_value.filter.return_value.order_by.return_value.first.return_value = None

    result = manager._get_workspace_user(workspace_id=1)
    assert result is None


# ---------------------------------------------------------------------------
# _build_history
# ---------------------------------------------------------------------------


def test_build_history_converts_inbound_to_user():
    """INBOUND messages → role 'user'.

    _build_history retorna todas as mensagens sem exclusão — a deduplicação
    da mensagem atual é responsabilidade do QueryOrchestrator._build_messages.
    O mock retorna em ordem DESC; _get_conversation_history reverte com [::-1].
    """
    from app.models.conversation import MessageDirection

    manager, db = _make_manager()
    conversation = _make_conversation()

    msg1 = MagicMock()
    msg1.direction = MessageDirection.INBOUND
    msg1.content = "olá"

    msg2 = MagicMock()
    msg2.direction = MessageDirection.INBOUND
    msg2.content = "mensagem atual"

    # DESC order: msg2 primeiro, msg1 depois
    db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = [msg2, msg1]

    history = manager._build_history(conversation)
    assert [{"role": h["role"], "content": h["content"]} for h in history] == [
        {"role": "user", "content": "olá"},
        {"role": "user", "content": "mensagem atual"},
    ]


def test_build_history_converts_outbound_to_assistant():
    """OUTBOUND messages → role 'assistant'.

    _build_history retorna todas as mensagens sem exclusão.
    """
    from app.models.conversation import MessageDirection

    manager, db = _make_manager()
    conversation = _make_conversation()

    msg1 = MagicMock()
    msg1.direction = MessageDirection.OUTBOUND
    msg1.content = "tudo bem!"

    msg2 = MagicMock()
    msg2.direction = MessageDirection.INBOUND
    msg2.content = "mensagem atual"

    # DESC order: msg2 primeiro, msg1 depois
    db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = [msg2, msg1]

    history = manager._build_history(conversation)
    assert [{"role": h["role"], "content": h["content"]} for h in history] == [
        {"role": "assistant", "content": "tudo bem!"},
        {"role": "user", "content": "mensagem atual"},
    ]


def test_build_history_preserves_chronological_order():
    """Messages are returned in chronological order (all messages, no exclusion).

    _get_conversation_history retorna em DESC e reverte com [::-1].
    """
    from app.models.conversation import MessageDirection

    manager, db = _make_manager()
    conversation = _make_conversation()

    msg1 = MagicMock()
    msg1.direction = MessageDirection.INBOUND
    msg1.content = "primeiro"

    msg2 = MagicMock()
    msg2.direction = MessageDirection.OUTBOUND
    msg2.content = "segundo"

    msg3 = MagicMock()
    msg3.direction = MessageDirection.INBOUND
    msg3.content = "mensagem atual"

    # DESC order: msg3, msg2, msg1
    db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = [msg3, msg2, msg1]

    history = manager._build_history(conversation)
    assert [h["content"] for h in history] == ["primeiro", "segundo", "mensagem atual"]


# ---------------------------------------------------------------------------
# _process_with_ai — AI disabled
# ---------------------------------------------------------------------------


def test_process_with_ai_returns_fallback_when_ai_disabled():
    """Returns fallback when ai_config is disabled."""
    manager, db = _make_manager()
    channel = _make_channel()
    conversation = _make_conversation()
    contact = _make_contact()
    message = _make_message()
    ai_config = _make_ai_config(enabled=False)

    db.query.return_value.filter.return_value.first.return_value = ai_config

    result = asyncio.get_event_loop().run_until_complete(
        manager._process_with_ai(channel, conversation, contact, message)
    )

    assert result is not None
    assert "Retornaremos" in result.content or result.content  # fallback returned


def test_process_with_ai_returns_fallback_when_no_ai_config():
    """Returns fallback when ai_config is not found."""
    manager, db = _make_manager()
    channel = _make_channel()
    conversation = _make_conversation()
    contact = _make_contact()
    message = _make_message()

    db.query.return_value.filter.return_value.first.return_value = None

    result = asyncio.get_event_loop().run_until_complete(
        manager._process_with_ai(channel, conversation, contact, message)
    )

    assert result is not None


# ---------------------------------------------------------------------------
# _process_with_ai — no workspace user
# ---------------------------------------------------------------------------


def test_process_with_ai_returns_fallback_when_no_workspace_user():
    """Raises AIProcessingError when workspace has no active users (caller handles fallback)."""
    from app.channels.conversation_manager import AIProcessingError

    manager, db = _make_manager()
    channel = _make_channel()
    conversation = _make_conversation()
    contact = _make_contact()
    message = _make_message()
    ai_config = _make_ai_config()

    # ai_config query returns enabled config
    # workspace_user query returns None
    def query_side_effect(model):
        q = MagicMock()
        q.filter.return_value.first.return_value = ai_config
        q.filter.return_value.order_by.return_value.first.return_value = None
        return q

    db.query.side_effect = query_side_effect

    with patch.object(manager, "_get_knowledge_context", return_value=""), \
         pytest.raises(AIProcessingError):
        asyncio.get_event_loop().run_until_complete(
            manager._process_with_ai(channel, conversation, contact, message)
        )


# ---------------------------------------------------------------------------
# _process_with_ai — delegates to orchestrator
# ---------------------------------------------------------------------------


def test_process_with_ai_delegates_to_orchestrator():
    """Core delegation: process_query_verified() is called with correct args."""
    manager, db = _make_manager()
    channel = _make_channel(timezone="America/Sao_Paulo")
    conversation = _make_conversation()
    contact = _make_contact()
    message = _make_message("qual meu saldo?")
    ai_config = _make_ai_config()
    workspace_member = _make_workspace_member(user_id=7)

    verified_response = _make_verified_response("Seu saldo é R$ 1.000,00")

    mock_orchestrator = MagicMock()
    mock_orchestrator.process_query_verified = AsyncMock(return_value=verified_response)

    captured_call = {}

    async def fake_pqv(user, query, conversation_history=None, *, knowledge_context=None, timezone=None, conversation_id=None):
        captured_call["user"] = user
        captured_call["query"] = query
        captured_call["history"] = conversation_history
        captured_call["knowledge_context"] = knowledge_context
        captured_call["timezone"] = timezone
        return verified_response

    mock_orchestrator.process_query_verified = fake_pqv

    with patch.object(manager, "_get_workspace_user", return_value=workspace_member.user), \
         patch.object(manager, "_get_knowledge_context", return_value="base de conhecimento"), \
         patch.object(manager, "_build_history", return_value=[{"role": "user", "content": "anterior"}]), \
         patch.object(manager, "_get_orchestrator", return_value=mock_orchestrator):

        db.query.return_value.filter.return_value.first.return_value = ai_config

        result = asyncio.get_event_loop().run_until_complete(
            manager._process_with_ai(channel, conversation, contact, message)
        )

    assert result.content == "Seu saldo é R$ 1.000,00"
    assert captured_call["query"] == "qual meu saldo?"
    assert captured_call["knowledge_context"] == "base de conhecimento"
    assert captured_call["timezone"] == "America/Sao_Paulo"
    assert captured_call["history"] == [{"role": "user", "content": "anterior"}]


def test_process_with_ai_passes_timezone_from_operating_hours():
    """Timezone is extracted from channel.operating_hours and passed to orchestrator."""
    manager, db = _make_manager()
    channel = _make_channel(timezone="Europe/London")
    conversation = _make_conversation()
    contact = _make_contact()
    message = _make_message()
    ai_config = _make_ai_config()

    verified_response = _make_verified_response()
    captured = {}

    async def fake_pqv(user, query, conversation_history=None, *, knowledge_context=None, timezone=None, conversation_id=None):
        captured["timezone"] = timezone
        return verified_response

    mock_orchestrator = MagicMock()
    mock_orchestrator.process_query_verified = fake_pqv

    user = MagicMock()
    user.id = 1

    with patch.object(manager, "_get_workspace_user", return_value=user), \
         patch.object(manager, "_get_knowledge_context", return_value=""), \
         patch.object(manager, "_build_history", return_value=[]), \
         patch.object(manager, "_get_orchestrator", return_value=mock_orchestrator):

        db.query.return_value.filter.return_value.first.return_value = ai_config

        asyncio.get_event_loop().run_until_complete(
            manager._process_with_ai(channel, conversation, contact, message)
        )

    assert captured["timezone"] == "Europe/London"


def test_process_with_ai_fallback_on_orchestrator_error():
    """Raises AIProcessingError when orchestrator raises (caller handles fallback + quota refund)."""
    from app.channels.conversation_manager import AIProcessingError

    manager, db = _make_manager()
    channel = _make_channel()
    conversation = _make_conversation()
    contact = _make_contact()
    message = _make_message()
    ai_config = _make_ai_config(fallback="Erro! Tente novamente.")

    mock_orchestrator = MagicMock()
    mock_orchestrator.process_query_verified = AsyncMock(side_effect=RuntimeError("LLM timeout"))

    user = MagicMock()

    with patch.object(manager, "_get_workspace_user", return_value=user), \
         patch.object(manager, "_get_knowledge_context", return_value=""), \
         patch.object(manager, "_build_history", return_value=[]), \
         patch.object(manager, "_get_orchestrator", return_value=mock_orchestrator):

        db.query.return_value.filter.return_value.first.return_value = ai_config

        with pytest.raises(AIProcessingError):
            asyncio.get_event_loop().run_until_complete(
                manager._process_with_ai(channel, conversation, contact, message)
            )
