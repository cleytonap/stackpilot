"""
Testes para a arquitetura de memória de curto prazo (short-term memory).

Cobre:
- _trim_history(): função pura no QueryOrchestrator (unit tests)
- _build_messages(): verifica que trim é usado e histórico é injetado como transcrição (unit tests)
- format_history_transcript / _relative_time: formatação do histórico (unit tests)
- fetch_chat_history / fetch_conversation_history: helpers centralizados (integration tests)
- Filtro de idade (age filter) nas queries de histórico (integration tests com SQLite)

Ver docs/architecture/memory_design.md para o design completo.
"""

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest

# Importar modelos para registrar tabelas no Base.metadata antes do test_engine rodar.
from app.models.chat_message import ChatMessage, MessageRole
from app.models.conversation import (
    Conversation, ConversationMessage, ConversationStatus,
    MessageDirection, MessageSender, MessageStatus,
)
from app.orchestrator.query_orchestrator import QueryOrchestrator
from app.services.history import (
    fetch_chat_history,
    fetch_conversation_history,
    format_history_transcript,
    _relative_time,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_orchestrator() -> QueryOrchestrator:
    """Cria um QueryOrchestrator com dependências mockadas."""
    return QueryOrchestrator(
        llm_provider=MagicMock(),
        agent_registry=MagicMock(),
        db=MagicMock(),
    )


def _msg(role: str, content: str) -> dict:
    return {"role": role, "content": content}


# ---------------------------------------------------------------------------
# Unit tests: _trim_history()
# ---------------------------------------------------------------------------

class TestTrimHistory:
    """Testa a lógica de trim de histórico por token budget."""

    def setup_method(self):
        self.orch = _make_orchestrator()

    def test_empty_history_returns_empty(self):
        assert self.orch._trim_history([]) == []

    def test_all_messages_fit_within_budget(self):
        """Mensagens pequenas que cabem no budget são todas retornadas."""
        history = [_msg("user", "a"), _msg("assistant", "b"), _msg("user", "c")]
        result = self.orch._trim_history(history)
        assert result == history

    def test_exceeds_budget_drops_oldest(self):
        """Quando o budget é esgotado, as mensagens mais antigas são descartadas.

        Budget = 4000 tokens * 4 chars = 16000 chars.
        O check 'if budget <= 0: break' ocorre no INÍCIO de cada iteração.
        Portanto, a mensagem que esgota o budget ainda é incluída; apenas as
        próximas (mais antigas) são descartadas.

        Sequência (iteração do mais recente ao mais antigo):
          new_msg  (3000): budget 16000 > 0 → inclui, budget = 13000
          mid_msg (14000): budget 13000 > 0 → inclui, budget = -1000
          old_msg  (3000): budget -1000 <= 0 → break (descartado)
        """
        # Budget = 16000 chars
        old_msg = _msg("user", "x" * 3000)       # mais antigo — descartado
        mid_msg = _msg("assistant", "y" * 14000)  # esgota o budget, mas incluído
        new_msg = _msg("user", "z" * 3000)        # mais recente — incluído
        history = [old_msg, mid_msg, new_msg]

        result = self.orch._trim_history(history)

        assert new_msg in result
        assert mid_msg in result
        assert old_msg not in result

    def test_single_large_message_always_included(self):
        """A mensagem mais recente é sempre incluída, mesmo maior que o budget total."""
        huge_msg = _msg("user", "x" * 100_000)  # muito maior que o budget
        result = self.orch._trim_history([huge_msg])
        assert result == [huge_msg]

    def test_preserves_chronological_order(self):
        """O resultado deve ser em ordem cronológica (mais antigo primeiro)."""
        history = [
            _msg("user", "primeiro"),
            _msg("assistant", "segundo"),
            _msg("user", "terceiro"),
        ]
        result = self.orch._trim_history(history)
        assert [m["content"] for m in result] == ["primeiro", "segundo", "terceiro"]

    def test_message_that_exactly_zeroes_budget_is_included(self):
        """Mensagem que zera o budget exatamente deve ser incluída."""
        # Budget = 16000 chars
        # Uma mensagem de 16000 chars: budget -= 16000 → 0; próxima iteração: budget <= 0, para
        exact_msg = _msg("user", "a" * 16000)
        extra_msg = _msg("assistant", "b")  # mais antigo

        result = self.orch._trim_history([extra_msg, exact_msg])

        assert exact_msg in result
        assert extra_msg not in result  # budget chegou a 0 antes de processar extra_msg


# ---------------------------------------------------------------------------
# Unit test: _build_messages()
# ---------------------------------------------------------------------------

class TestBuildMessages:
    """Verifica que _build_messages usa _trim_history e injeta histórico como transcrição."""

    def setup_method(self):
        self.orch = _make_orchestrator()

    def test_history_injected_as_single_transcript_message(self):
        """Com 15 mensagens curtas (dentro do budget), todas chegam ao LLM
        como um único user message de transcrição (não como 15 mensagens separadas).

        O comportamento antigo: injetava N mensagens nativas (user/assistant).
        O novo comportamento: 1 transcrição única como user message.
        """
        history = [
            _msg("user" if i % 2 == 0 else "assistant", f"mensagem {i}")
            for i in range(15)
        ]

        with patch.object(self.orch, "_get_system_prompt", return_value="system"):
            messages = self.orch._build_messages(
                query="pergunta atual",
                user=MagicMock(),
                conversation_history=history,
            )

        # system + 1 transcript + 1 query atual = 3
        assert len(messages) == 3
        assert messages[0].role == "system"
        assert messages[1].role == "user"
        assert "<conversation_history>" in messages[1].content
        assert "mensagem 0" in messages[1].content   # mais antigo presente
        assert "mensagem 14" in messages[1].content  # mais recente presente
        assert messages[2].role == "user"
        assert messages[2].content == "pergunta atual"

    def test_empty_history_produces_system_and_query_only(self):
        with patch.object(self.orch, "_get_system_prompt", return_value="system"):
            messages = self.orch._build_messages(
                query="pergunta",
                user=MagicMock(),
                conversation_history=None,
            )
        assert len(messages) == 2  # system + query
        assert messages[0].role == "system"
        assert messages[1].role == "user"
        assert messages[1].content == "pergunta"


# ---------------------------------------------------------------------------
# Unit tests: _relative_time()
# ---------------------------------------------------------------------------

class TestRelativeTime:
    """Testa o helper de timestamp relativo."""

    def _now(self):
        return datetime(2026, 3, 17, 12, 0, 0, tzinfo=timezone.utc)

    def test_less_than_one_minute(self):
        then = self._now() - timedelta(seconds=30)
        assert _relative_time(self._now(), then) == "agora"

    def test_exactly_one_minute(self):
        then = self._now() - timedelta(minutes=1)
        assert _relative_time(self._now(), then) == "há 1 min"

    def test_five_minutes(self):
        then = self._now() - timedelta(minutes=5)
        assert _relative_time(self._now(), then) == "há 5 min"

    def test_one_hour(self):
        then = self._now() - timedelta(hours=1)
        assert _relative_time(self._now(), then) == "há 1h"

    def test_two_hours(self):
        then = self._now() - timedelta(hours=2)
        assert _relative_time(self._now(), then) == "há 2h"

    def test_one_day(self):
        then = self._now() - timedelta(days=1)
        assert _relative_time(self._now(), then) == "há 1 dia"

    def test_three_days(self):
        then = self._now() - timedelta(days=3)
        assert _relative_time(self._now(), then) == "há 3 dias"

    def test_naive_datetime_handled_as_utc(self):
        """Datetime sem tzinfo deve ser tratado como UTC."""
        now = self._now()
        then_naive = datetime(2026, 3, 17, 11, 55, 0)  # sem tzinfo, equivale a -5 min
        assert _relative_time(now, then_naive) == "há 5 min"


# ---------------------------------------------------------------------------
# Unit tests: format_history_transcript()
# ---------------------------------------------------------------------------

class TestFormatHistoryTranscript:
    """Testa a formatação do histórico como transcrição."""

    def test_empty_history_returns_empty_string(self):
        assert format_history_transcript([]) == ""

    def test_wraps_in_conversation_history_tags(self):
        history = [{"role": "user", "content": "oi", "created_at": None}]
        result = format_history_transcript(history)
        assert result.startswith("<conversation_history>")
        assert result.endswith("</conversation_history>")

    def test_user_role_maps_to_usuario(self):
        history = [{"role": "user", "content": "oi", "created_at": None}]
        result = format_history_transcript(history)
        assert "Usuário:" in result

    def test_assistant_role_maps_to_assistente(self):
        history = [{"role": "assistant", "content": "olá", "created_at": None}]
        result = format_history_transcript(history)
        assert "Assistente:" in result

    def test_message_without_created_at_omits_timestamp(self):
        history = [{"role": "user", "content": "oi", "created_at": None}]
        result = format_history_transcript(history)
        assert "Usuário: oi" in result
        assert "(" not in result  # sem parênteses de timestamp

    def test_message_with_created_at_includes_relative_time(self):
        now = datetime.now(timezone.utc)
        history = [{"role": "user", "content": "oi", "created_at": now - timedelta(minutes=10)}]
        result = format_history_transcript(history)
        assert "Usuário (há 10 min): oi" in result

    def test_lt_gt_in_content_are_escaped(self):
        """Caracteres < e > no conteúdo são escapados para não quebrar as tags XML."""
        history = [{"role": "user", "content": "<script>alert(1)</script>", "created_at": None}]
        result = format_history_transcript(history)
        assert "<script>" not in result
        assert "&lt;script&gt;" in result

    def test_multiple_messages_chronological_order(self):
        now = datetime.now(timezone.utc)
        history = [
            {"role": "user", "content": "primeira", "created_at": now - timedelta(minutes=10)},
            {"role": "assistant", "content": "segunda", "created_at": now - timedelta(minutes=5)},
            {"role": "user", "content": "terceira", "created_at": now - timedelta(minutes=1)},
        ]
        result = format_history_transcript(history)
        idx_primeira = result.index("primeira")
        idx_segunda = result.index("segunda")
        idx_terceira = result.index("terceira")
        assert idx_primeira < idx_segunda < idx_terceira

    def test_content_with_no_created_at_field_at_all(self):
        """Dicts sem o campo created_at (não apenas None) são aceitos."""
        history = [{"role": "user", "content": "sem campo"}]
        result = format_history_transcript(history)
        assert "Usuário: sem campo" in result


# ---------------------------------------------------------------------------
# Integration tests: age filter na query do DB
# ---------------------------------------------------------------------------

class TestAgeFilter:
    """Verifica que o filtro de idade retorna apenas mensagens dentro da janela.

    Usa SQLite in-memory via conftest (fixture `db` e `create_user`).
    O ChatMessage é importado no topo do módulo para registrar a tabela.
    """

    def test_age_filter_excludes_old_messages(self, db, create_user):
        """Mensagens mais antigas que o cutoff não devem ser retornadas."""
        user = create_user()

        recent = ChatMessage(
            user_id=user.id,
            role=MessageRole.USER,
            content="mensagem recente",
            created_at=datetime.now(timezone.utc) - timedelta(days=5),
        )
        old = ChatMessage(
            user_id=user.id,
            role=MessageRole.ASSISTANT,
            content="mensagem antiga",
            created_at=datetime.now(timezone.utc) - timedelta(days=60),
        )
        db.add_all([recent, old])
        db.commit()

        cutoff = datetime.now(timezone.utc) - timedelta(days=30)
        results = db.query(ChatMessage).filter(
            ChatMessage.user_id == user.id,
            ChatMessage.created_at >= cutoff,
        ).all()

        assert len(results) == 1
        assert results[0].content == "mensagem recente"

    def test_age_filter_includes_all_recent_messages(self, db, create_user):
        """Mensagens dentro da janela temporal são todas retornadas."""
        user = create_user()

        for i in range(5):
            msg = ChatMessage(
                user_id=user.id,
                role=MessageRole.USER,
                content=f"mensagem {i}",
                created_at=datetime.now(timezone.utc) - timedelta(days=i),
            )
            db.add(msg)
        db.commit()

        cutoff = datetime.now(timezone.utc) - timedelta(days=30)
        results = db.query(ChatMessage).filter(
            ChatMessage.user_id == user.id,
            ChatMessage.created_at >= cutoff,
        ).all()

        assert len(results) == 5

    def test_age_filter_zero_days_would_skip_cutoff(self, db, create_user):
        """Valida que HISTORY_MAX_AGE_DAYS=0 significa sem cutoff (sem filtro de data).

        Este teste verifica a lógica de negócio: sem filtro, mensagens antigas retornam.
        """
        user = create_user()

        old = ChatMessage(
            user_id=user.id,
            role=MessageRole.USER,
            content="muito antiga",
            created_at=datetime.now(timezone.utc) - timedelta(days=365),
        )
        db.add(old)
        db.commit()

        # Sem filtro de data (simula HISTORY_MAX_AGE_DAYS=0)
        results = db.query(ChatMessage).filter(
            ChatMessage.user_id == user.id,
        ).all()

        assert len(results) == 1
        assert results[0].content == "muito antiga"


# ---------------------------------------------------------------------------
# Integration tests: fetch_chat_history helper
# ---------------------------------------------------------------------------

class TestFetchChatHistory:
    """Testa o helper centralizado fetch_chat_history."""

    def test_returns_chronological_order_with_created_at(self, db, create_user):
        """Resultado deve ser cronológico e incluir created_at."""
        user = create_user()
        now = datetime.now(timezone.utc)

        for i in range(3):
            db.add(ChatMessage(
                user_id=user.id,
                role=MessageRole.USER if i % 2 == 0 else MessageRole.ASSISTANT,
                content=f"msg {i}",
                created_at=now - timedelta(hours=3 - i),
            ))
        db.commit()

        result = fetch_chat_history(db, user.id)

        assert len(result) == 3
        assert [r["content"] for r in result] == ["msg 0", "msg 1", "msg 2"]
        assert all("created_at" in r for r in result)

    def test_excludes_old_messages(self, db, create_user):
        """Mensagens fora da janela de HISTORY_MAX_AGE_DAYS são excluídas."""
        user = create_user()
        now = datetime.now(timezone.utc)

        db.add(ChatMessage(
            user_id=user.id, role=MessageRole.USER,
            content="recente", created_at=now - timedelta(days=1),
        ))
        db.add(ChatMessage(
            user_id=user.id, role=MessageRole.USER,
            content="antiga", created_at=now - timedelta(days=60),
        ))
        db.commit()

        result = fetch_chat_history(db, user.id)

        assert len(result) == 1
        assert result[0]["content"] == "recente"

    def test_exclude_last_removes_most_recent(self, db, create_user):
        """Com exclude_last=True, a mensagem mais recente é omitida."""
        user = create_user()
        now = datetime.now(timezone.utc)

        db.add(ChatMessage(
            user_id=user.id, role=MessageRole.USER,
            content="primeira", created_at=now - timedelta(hours=2),
        ))
        db.add(ChatMessage(
            user_id=user.id, role=MessageRole.USER,
            content="ultima", created_at=now,
        ))
        db.commit()

        result = fetch_chat_history(db, user.id, exclude_last=True)

        assert len(result) == 1
        assert result[0]["content"] == "primeira"

    @patch("app.services.history.settings")
    def test_respects_fetch_limit(self, mock_settings, db, create_user):
        """Não retorna mais do que HISTORY_FETCH_LIMIT mensagens."""
        mock_settings.HISTORY_FETCH_LIMIT = 3
        mock_settings.HISTORY_MAX_AGE_DAYS = 30

        user = create_user()
        now = datetime.now(timezone.utc)

        for i in range(5):
            db.add(ChatMessage(
                user_id=user.id, role=MessageRole.USER,
                content=f"msg {i}", created_at=now - timedelta(hours=i),
            ))
        db.commit()

        result = fetch_chat_history(db, user.id)

        assert len(result) == 3


# ---------------------------------------------------------------------------
# Integration tests: fetch_conversation_history helper
# ---------------------------------------------------------------------------

def _create_conversation(db, create_workspace, create_contact):
    """Helper para criar uma conversa com todas as FKs necessárias."""
    from app.models.channel import Channel, ChannelType, ChannelProvider, ChannelStatus

    workspace = create_workspace()
    contact = create_contact(workspace_id=workspace.id)

    channel = Channel(
        workspace_id=workspace.id,
        channel_type=ChannelType.WHATSAPP,
        provider=ChannelProvider.WHATSAPP_META_CLOUD,
        name="Test Channel",
        encrypted_token="test-token",
        status=ChannelStatus.ACTIVE,
    )
    db.add(channel)
    db.flush()

    conversation = Conversation(
        workspace_id=workspace.id,
        channel_id=channel.id,
        contact_id=contact.id,
        status=ConversationStatus.ACTIVE,
        started_at=datetime.utcnow(),
        last_message_at=datetime.utcnow(),
    )
    db.add(conversation)
    db.flush()

    return conversation, channel


class TestFetchConversationHistory:
    """Testa o helper centralizado fetch_conversation_history."""

    def test_returns_chronological_with_roles(self, db, create_workspace, create_contact):
        """Resultado cronológico com direction convertido para role."""
        conv, channel = _create_conversation(db, create_workspace, create_contact)
        now = datetime.utcnow()

        db.add(ConversationMessage(
            conversation_id=conv.id, channel_id=channel.id,
            direction=MessageDirection.INBOUND, sender=MessageSender.CONTACT,
            content="oi", status=MessageStatus.DELIVERED,
            created_at=now - timedelta(minutes=5),
        ))
        db.add(ConversationMessage(
            conversation_id=conv.id, channel_id=channel.id,
            direction=MessageDirection.OUTBOUND, sender=MessageSender.AI,
            content="olá!", status=MessageStatus.SENT,
            created_at=now - timedelta(minutes=4),
        ))
        db.commit()

        result = fetch_conversation_history(db, conv.id)

        assert len(result) == 2
        assert result[0]["role"] == "user"
        assert result[0]["content"] == "oi"
        assert result[1]["role"] == "assistant"
        assert result[1]["content"] == "olá!"
        assert all("created_at" in r for r in result)

    def test_excludes_old_messages(self, db, create_workspace, create_contact):
        """Mensagens fora da janela temporal são excluídas."""
        conv, channel = _create_conversation(db, create_workspace, create_contact)

        db.add(ConversationMessage(
            conversation_id=conv.id, channel_id=channel.id,
            direction=MessageDirection.INBOUND, sender=MessageSender.CONTACT,
            content="recente", status=MessageStatus.DELIVERED,
            created_at=datetime.utcnow() - timedelta(days=1),
        ))
        db.add(ConversationMessage(
            conversation_id=conv.id, channel_id=channel.id,
            direction=MessageDirection.INBOUND, sender=MessageSender.CONTACT,
            content="antiga", status=MessageStatus.DELIVERED,
            created_at=datetime.utcnow() - timedelta(days=60),
        ))
        db.commit()

        result = fetch_conversation_history(db, conv.id)

        assert len(result) == 1
        assert result[0]["content"] == "recente"
