"""
Testes para ConfirmationService (Fase 1 — HITL V1).

Cobre:
- _is_confirmation: movida para _confirmation_utils (backward-compat via re-export)
- ConfirmationService.save_pending: persiste JSON correto
- ConfirmationService.consume_pending: todos os ramos (execute, expired, discard, None)
- ConfirmationService.clear: remove pending após execução
- ToolExecutor: pre-scan de WRITEs com conversation (batch abortado + pending salvo)
- ToolExecutor: batch só de READs com conversation (executa normalmente)
"""

import pytest
import secrets
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from app.orchestrator._confirmation_utils import _is_confirmation
from app.orchestrator.confirmation_service import ConfirmationService, PendingResolution
from app.orchestrator.tool_executor import ToolExecutor, _is_confirmation as _is_conf_reexport
from app.agents.base import BaseAgent, AgentResponse
from app.models.ai_config import ActionCategory


# ─── Helpers ─────────────────────────────────────────────────────────────────


def _mock_conversation(pending_action=None):
    """Conversation mock leve para testes unitários do ConfirmationService."""
    conv = MagicMock()
    conv.id = 1
    conv.pending_action = pending_action
    return conv


def _make_db_conversation(db, *, pending_action=None):
    """Cria Conversation real no DB para testes de integração com ToolExecutor."""
    from app.models.workspace import Workspace
    from app.models.subscription import Subscription, PlanType
    from app.models.channel import Channel, ChannelType, ChannelProvider
    from app.models.contact import Contact
    from app.models.conversation import Conversation

    slug = f"ws-cs-{secrets.token_hex(4)}"
    ws = Workspace(name="WS", slug=slug)
    db.add(ws)
    db.flush()

    db.add(Subscription(workspace_id=ws.id, plan_type=PlanType.FREE.value, is_active=True))

    contact = Contact(
        workspace_id=ws.id,
        channel_type="whatsapp",
        channel_identifier=f"+5511{secrets.token_hex(5)}",
        first_contact_at=datetime.utcnow(),
        last_contact_at=datetime.utcnow(),
    )
    db.add(contact)
    db.flush()

    channel = Channel(
        workspace_id=ws.id,
        name="WA Test",
        channel_type=ChannelType.WHATSAPP.value,
        provider=ChannelProvider.WHATSAPP_META_CLOUD,
        encrypted_token="fake_encrypted_token",
        is_active=True,
    )
    db.add(channel)
    db.flush()

    conv = Conversation(
        workspace_id=ws.id,
        channel_id=channel.id,
        contact_id=contact.id,
        pending_action=pending_action,
    )
    db.add(conv)
    db.flush()
    return conv


class FakeWriteAgent(BaseAgent):
    name = "fake"
    display_name = "Fake"
    description = "Test agent"
    version = "1.0"

    def get_capabilities(self):
        return {
            "actions": {
                "list_items": {"category": "read", "description": "List", "parameters": {}},
                "create_item": {"category": "create", "description": "Create", "parameters": {"name": "Name"}},
                "delete_item": {"category": "delete", "description": "Delete", "parameters": {"id": "ID"}},
            }
        }

    async def execute_action(self, action, params, credentials):
        return AgentResponse(success=True, data={"ok": True}, agent_name=self.name)

    def validate_credentials(self, credentials):
        return True


def _make_tool_executor(db):
    registry = MagicMock()
    registry.get_agent.return_value = FakeWriteAgent()
    registry.list_agents.return_value = ["fake"]
    return ToolExecutor(agent_registry=registry, db=db)


class _FakeToolCall:
    def __init__(self, name, arguments=None, id="tc-1"):
        self.name = name
        self.arguments = arguments or {}
        self.id = id


# ─── _is_confirmation re-export ──────────────────────────────────────────────


class TestIsConfirmationReexport:
    def test_imported_from_tool_executor(self):
        assert _is_conf_reexport is _is_confirmation

    def test_shared_module_tokens(self):
        assert _is_confirmation("sim")
        assert _is_confirmation("ok")
        assert not _is_confirmation("não")


# ─── ConfirmationService.save_pending ────────────────────────────────────────


class TestSavePending:

    def test_persists_correct_json(self):
        conv = _mock_conversation()
        db = MagicMock()
        svc = ConfirmationService(db)
        svc.save_pending(
            conversation=conv,
            tool_name="create_payment",
            tool_args_pre_enrich={"valor": 500, "destinatario": "João"},
            prompt="Confirma pagamento de R$500 para João?",
        )
        raw = conv.pending_action
        assert raw["tool_name"] == "create_payment"
        assert raw["tool_args_pre_enrich"] == {"valor": 500, "destinatario": "João"}
        assert raw["prompt"] == "Confirma pagamento de R$500 para João?"
        assert "expires_at" in raw
        db.commit.assert_called_once()

    def test_expires_at_is_future(self):
        conv = _mock_conversation()
        svc = ConfirmationService(MagicMock())
        svc.save_pending(conv, "t", {}, "msg")
        expires_at = datetime.fromisoformat(conv.pending_action["expires_at"])
        assert expires_at > datetime.utcnow()

    def test_args_are_pre_enrich(self):
        """Args salvos não devem ter _workspace_id ou _timezone (pré-enrich)."""
        conv = _mock_conversation()
        svc = ConfirmationService(MagicMock())
        args = {"valor": 100}
        svc.save_pending(conv, "t", args, "msg")
        assert "_workspace_id" not in conv.pending_action["tool_args_pre_enrich"]
        assert "_timezone" not in conv.pending_action["tool_args_pre_enrich"]


# ─── ConfirmationService.consume_pending ─────────────────────────────────────


class TestConsumePending:

    def test_none_when_no_pending(self):
        conv = _mock_conversation()
        svc = ConfirmationService(MagicMock())
        assert svc.consume_pending(conv, "sim") is None

    def test_execute_on_confirmation(self):
        expires = (datetime.utcnow() + timedelta(minutes=5)).isoformat()
        conv = _mock_conversation(pending_action={
            "tool_name": "create_payment",
            "tool_args_pre_enrich": {"valor": 500},
            "prompt": "Confirma?",
            "expires_at": expires,
        })
        svc = ConfirmationService(MagicMock())
        result = svc.consume_pending(conv, "sim")

        assert result is not None
        assert result.kind == "execute"
        assert result.pending.tool_name == "create_payment"
        assert result.pending.tool_args == {"valor": 500}

    def test_execute_does_not_clear_pending(self):
        """consume_pending kind=execute NÃO limpa o pending — caller é responsável."""
        expires = (datetime.utcnow() + timedelta(minutes=5)).isoformat()
        conv = _mock_conversation(pending_action={
            "tool_name": "create_payment",
            "tool_args_pre_enrich": {},
            "prompt": "Confirma?",
            "expires_at": expires,
        })
        svc = ConfirmationService(MagicMock())
        svc.consume_pending(conv, "sim")
        assert conv.pending_action is not None  # ainda presente

    def test_discard_on_other_subject(self):
        expires = (datetime.utcnow() + timedelta(minutes=5)).isoformat()
        conv = _mock_conversation(pending_action={
            "tool_name": "delete_product",
            "tool_args_pre_enrich": {},
            "prompt": "Confirma exclusão?",
            "expires_at": expires,
        })
        db = MagicMock()
        svc = ConfirmationService(db)
        result = svc.consume_pending(conv, "qual foi meu faturamento de ontem?")

        assert result.kind == "discard"
        assert conv.pending_action is None
        db.commit.assert_called_once()

    def test_expired_plus_confirmation(self):
        past = (datetime.utcnow() - timedelta(minutes=10)).isoformat()
        conv = _mock_conversation(pending_action={
            "tool_name": "create_payment",
            "tool_args_pre_enrich": {},
            "prompt": "Confirma?",
            "expires_at": past,
        })
        svc = ConfirmationService(MagicMock())
        result = svc.consume_pending(conv, "sim")

        assert result.kind == "expired"
        assert "expirou" in result.message
        assert conv.pending_action is None

    def test_expired_plus_other_query(self):
        """Pending expirado + outra query → descarta silenciosamente, retorna None."""
        past = (datetime.utcnow() - timedelta(minutes=10)).isoformat()
        conv = _mock_conversation(pending_action={
            "tool_name": "create_payment",
            "tool_args_pre_enrich": {},
            "prompt": "Confirma?",
            "expires_at": past,
        })
        svc = ConfirmationService(MagicMock())
        result = svc.consume_pending(conv, "qual meu saldo?")

        assert result is None
        assert conv.pending_action is None

    def test_various_confirmation_tokens(self):
        expires = (datetime.utcnow() + timedelta(minutes=5)).isoformat()
        base_pending = {
            "tool_name": "t",
            "tool_args_pre_enrich": {},
            "prompt": "p",
            "expires_at": expires,
        }
        for token in ("sim", "ok", "confirmo", "👍", "✅", "yes", "1"):
            conv = _mock_conversation(pending_action=dict(base_pending))
            svc = ConfirmationService(MagicMock())
            result = svc.consume_pending(conv, token)
            assert result.kind == "execute", f"Token '{token}' should trigger execute"


# ─── ConfirmationService.clear ───────────────────────────────────────────────


class TestClear:

    def test_clears_pending(self):
        expires = (datetime.utcnow() + timedelta(minutes=5)).isoformat()
        conv = _mock_conversation(pending_action={
            "tool_name": "t",
            "tool_args_pre_enrich": {},
            "prompt": "p",
            "expires_at": expires,
        })
        db = MagicMock()
        svc = ConfirmationService(db)
        svc.clear(conv)
        assert conv.pending_action is None
        db.commit.assert_called_once()

    def test_clear_is_idempotent(self):
        conv = _mock_conversation()
        svc = ConfirmationService(MagicMock())
        svc.clear(conv)
        assert conv.pending_action is None


# ─── ToolExecutor HITL pre-scan (integração com DB real) ─────────────────────


class TestToolExecutorHITLPrescan:

    @pytest.mark.asyncio
    async def test_write_batch_aborted_and_pending_saved(self, db):
        """Batch com WRITE → abortado, pending salvo no DB."""
        conv = _make_db_conversation(db)
        executor = _make_tool_executor(db)
        executor.set_conversation(conv)
        executor.set_user_query("cria um item")

        tc_write = _FakeToolCall("fake_create_item", {"name": "Produto X"})
        result = await executor.execute(user=MagicMock(), tool_calls=[tc_write])

        assert len(result.results) == 1
        assert result.results[0].data["status"] == "confirmation_required"
        # Pending salvo no DB
        db.refresh(conv)
        assert conv.pending_action is not None
        assert conv.pending_action["tool_name"] == "fake_create_item"
        assert conv.pending_action["tool_args_pre_enrich"] == {"name": "Produto X"}

    @pytest.mark.asyncio
    async def test_mixed_batch_first_write_wins(self, db):
        """Batch READ + WRITE → WRITE é pendente; READ descartado."""
        conv = _make_db_conversation(db)
        executor = _make_tool_executor(db)
        executor.set_conversation(conv)

        tc_read = _FakeToolCall("fake_list_items")
        tc_write = _FakeToolCall("fake_create_item", {"name": "X"})
        result = await executor.execute(user=MagicMock(), tool_calls=[tc_read, tc_write])

        assert result.results[0].data["status"] == "confirmation_required"
        db.refresh(conv)
        assert conv.pending_action["tool_name"] == "fake_create_item"

    @pytest.mark.asyncio
    async def test_read_only_batch_executes_normally(self, db):
        """Batch só de READs → pre-scan não aborta, não salva pending."""
        conv = _make_db_conversation(db)
        conv_id = conv.id
        assert conv.pending_action is None

        executor = _make_tool_executor(db)
        executor.set_conversation(conv)

        # Mocka _execute_single para não precisar de credentials ou user real
        async def fake_execute_single(user, tool_call, skip_guard=False):
            from app.orchestrator.tool_executor import ToolExecutionResult
            from app.verification.data_provenance import DataProvenance
            return ToolExecutionResult(
                tool_name=tool_call.name, success=True, data={"items": []}
            ), DataProvenance()

        executor._execute_single = fake_execute_single

        # Desabilitamos audit para evitar erros de serialização com MagicMock user
        from app.core.config import settings as _settings
        with patch.object(_settings, "AUDIT_TOOL_CALLS", False):
            tc_read = _FakeToolCall("fake_list_items")
            result = await executor.execute(user=MagicMock(), tool_calls=[tc_read])

        # Batch executou normalmente — pre-scan não aborta READs
        assert result.results[0].success is True
        assert result.results[0].data == {"items": []}
        # pending_action permanece None (save_pending nunca foi chamado)
        from app.models.conversation import Conversation as Conv
        fresh = db.query(Conv).filter(Conv.id == conv_id).first()
        assert fresh.pending_action is None

    @pytest.mark.asyncio
    async def test_no_conversation_skips_prescan(self):
        """Sem conversation → pre-scan pulado (usa fluxo legado)."""
        db = MagicMock()
        executor = _make_tool_executor(db)
        # sem set_conversation → _current_conversation is None

        # Mocka _execute_single para evitar acesso a DB real
        async def fake_execute_single(user, tool_call, skip_guard=False):
            from app.orchestrator.tool_executor import ToolExecutionResult
            return ToolExecutionResult(
                tool_name=tool_call.name,
                success=True,
                data={"status": "confirmation_required", "message": "legacy"},
            ), None

        executor._execute_single = fake_execute_single

        tc_write = _FakeToolCall("fake_create_item", {"name": "X"})
        result = await executor.execute(user=MagicMock(), tool_calls=[tc_write])
        # chegou no execute_single (fluxo legado), não no pre-scan
        assert result.results[0].data["status"] == "confirmation_required"

    @pytest.mark.asyncio
    async def test_reset_session_context_clears_conversation(self, db):
        """reset_session_context deve limpar _current_conversation."""
        conv = _make_db_conversation(db)
        executor = _make_tool_executor(db)
        executor.set_conversation(conv)
        assert executor._current_conversation is conv
        executor.reset_session_context()
        assert executor._current_conversation is None
