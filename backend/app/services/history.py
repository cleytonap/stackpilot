"""
Centraliza o fetch e a formatação de histórico de conversa para o LLM.

Funções de fetch (uma por modelo de dados):
- fetch_chat_history: para ChatMessage (REST API)
- fetch_conversation_history: para ConversationMessage (WhatsApp)

Funções de formatação:
- format_history_transcript: converte histórico em transcrição com timestamps relativos
- _relative_time: helper para timestamps relativos legíveis

Ambas as funções de fetch aplicam HISTORY_MAX_AGE_DAYS + HISTORY_FETCH_LIMIT do settings no SQL.
O trim por token budget permanece no QueryOrchestrator._trim_history().
A formatação ocorre após o trim, antes de montar o array para o LLM.

Ver docs/architecture/memory_design.md §2.2, §2.5 e §2.6.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.core.config import settings


def _relative_time(now: datetime, then: datetime) -> str:
    """Retorna timestamp relativo legível (ex: 'há 5 min', 'há 2h', 'há 3 dias').

    Args:
        now: Referência temporal (timezone-aware UTC).
        then: Timestamp da mensagem. Se naive, assume UTC.
    """
    if then.tzinfo is None:
        then = then.replace(tzinfo=timezone.utc)
    delta = now - then
    minutes = int(delta.total_seconds() / 60)
    if minutes < 1:
        return "agora"
    if minutes < 60:
        return f"há {minutes} min"
    hours = minutes // 60
    if hours < 24:
        return f"há {hours}h"
    days = hours // 24
    return f"há {days} dia{'s' if days > 1 else ''}"


def format_history_transcript(history: List[Dict[str, Any]]) -> str:
    """Formata histórico de conversa como transcrição com timestamps relativos.

    Converte o histórico de roles nativas (user/assistant) para uma transcrição
    textual dentro de tags <conversation_history>. Isso elimina o viés de
    "ownership" do LLM sobre respostas históricas — o modelo não trata mais
    respostas passadas como se fossem suas respostas recentes.

    Sanitização: caracteres < e > no conteúdo são escapados para &lt; e &gt;
    para evitar quebra dos delimitadores XML das tags de framing.

    Args:
        history: Lista de dicts {"role", "content", "created_at"} em ordem cronológica.
                 O campo "created_at" é opcional; se ausente, o timestamp é omitido.

    Returns:
        String com a transcrição formatada dentro de <conversation_history>,
        ou "" se history for vazio.
    """
    if not history:
        return ""

    now = datetime.now(timezone.utc)
    lines = []
    for msg in history:
        role_label = "Usuário" if msg.get("role") == "user" else "Assistente"
        created_at = msg.get("created_at")
        time_label = _relative_time(now, created_at) if created_at else ""
        prefix = f"{role_label} ({time_label})" if time_label else role_label
        content = msg.get("content", "").replace("<", "&lt;").replace(">", "&gt;")
        lines.append(f"{prefix}: {content}")

    return (
        "<conversation_history>\n"
        + "\n".join(lines)
        + "\n</conversation_history>"
    )


def fetch_chat_history(
    db: Session,
    user_id: int,
    *,
    exclude_last: bool = False,
) -> List[Dict[str, Any]]:
    """Busca histórico de ChatMessage (REST API endpoints).

    Args:
        db: Database session.
        user_id: ID do usuário.
        exclude_last: Se True, exclui a mensagem mais recente (útil quando
            o caller já salvou a mensagem do usuário antes de chamar).

    Returns:
        Lista de dicts {"role", "content", "created_at"} em ordem cronológica.
    """
    from app.models.chat_message import ChatMessage

    filters: list = [ChatMessage.user_id == user_id]
    if settings.HISTORY_MAX_AGE_DAYS > 0:
        cutoff = datetime.now(timezone.utc) - timedelta(days=settings.HISTORY_MAX_AGE_DAYS)
        filters.append(ChatMessage.created_at >= cutoff)

    rows = (
        db.query(ChatMessage)
        .filter(*filters)
        .order_by(ChatMessage.created_at.desc())
        .limit(settings.HISTORY_FETCH_LIMIT)
        .all()
    )

    # Exclui a mensagem mais recente (índice 0 pois está em desc order)
    start = 1 if exclude_last and rows else 0
    return [
        {
            "role": msg.role.value,
            "content": msg.content,
            "created_at": msg.created_at,
        }
        for msg in reversed(rows[start:])
    ]


def fetch_conversation_history(
    db: Session,
    conversation_id: int,
) -> List[Dict[str, Any]]:
    """Busca histórico de ConversationMessage (WhatsApp channels).

    Args:
        db: Database session.
        conversation_id: ID da conversa.

    Returns:
        Lista de dicts {"role", "content", "created_at"} em ordem cronológica.
        O campo "role" já é convertido de direction (INBOUND→"user", OUTBOUND→"assistant").
    """
    from app.models.conversation import ConversationMessage, MessageDirection

    filters: list = [ConversationMessage.conversation_id == conversation_id]
    if settings.HISTORY_MAX_AGE_DAYS > 0:
        # ConversationMessage.created_at é naive UTC (sem tzinfo) — usar utcnow() para comparação consistente.
        cutoff = datetime.utcnow() - timedelta(days=settings.HISTORY_MAX_AGE_DAYS)
        filters.append(ConversationMessage.created_at >= cutoff)

    rows = (
        db.query(ConversationMessage)
        .filter(*filters)
        .order_by(ConversationMessage.created_at.desc())
        .limit(settings.HISTORY_FETCH_LIMIT)
        .all()[::-1]
    )

    return [
        {
            "role": "user" if msg.direction == MessageDirection.INBOUND else "assistant",
            "content": msg.content,
            "created_at": msg.created_at,
        }
        for msg in rows
    ]
