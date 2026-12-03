"""ConfirmationService — HITL V1 para canais com Conversation persistida.

Substitui o mecanismo frágil de _check_side_effect_guard (compara query original
contra tokens) por persistência real de pending action no DB. Escopo restrito a
canais com Conversation (WhatsApp B2B + owner bot). Chat web/API mantêm o
comportamento legado sem alteração.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal, Optional

from sqlalchemy.orm import Session

from app.orchestrator._confirmation_utils import _is_confirmation

logger = logging.getLogger(__name__)


@dataclass
class PendingConfirmation:
    session_id: str
    tool_name: str
    tool_args: dict          # PRÉ-enriquecimento — re-enriquecido na confirmação
    confirmation_prompt: str
    expires_at: datetime


@dataclass
class PendingResolution:
    kind: Literal["execute", "expired", "discard"]
    pending: Optional[PendingConfirmation] = None
    message: Optional[str] = None


class ConfirmationService:
    """Gerencia confirmações pendentes via conversation.pending_action (JSON)."""

    EXPIRATION_MINUTES = 5

    def __init__(self, db: Session) -> None:
        self.db = db

    def save_pending(
        self,
        conversation,
        tool_name: str,
        tool_args_pre_enrich: dict,
        prompt: str,
    ) -> None:
        """Persiste confirmação pendente. tool_args devem ser PRÉ-enriquecimento."""
        expires_at = datetime.utcnow() + timedelta(minutes=self.EXPIRATION_MINUTES)
        conversation.pending_action = {
            "tool_name": tool_name,
            "tool_args_pre_enrich": tool_args_pre_enrich,
            "prompt": prompt,
            "expires_at": expires_at.isoformat(),
        }
        self.db.commit()
        logger.info(
            f"[ConfirmationService] Pending saved: tool={tool_name}, "
            f"expires={expires_at.isoformat()}"
        )

    def consume_pending(
        self,
        conversation,
        query: str,
    ) -> Optional[PendingResolution]:
        """Lê o pending, decide o que fazer e retorna a resolução.

        Retornos possíveis:
          - None                                    → sem pending (fluxo normal)
          - PendingResolution(kind="execute", ...)  → user confirmou, executar tool
          - PendingResolution(kind="expired", msg)  → expirou + user confirmou: avisar
          - PendingResolution(kind="discard")       → user mudou de assunto
        """
        raw = conversation.pending_action
        if not raw:
            return None

        expires_at = datetime.fromisoformat(raw["expires_at"])
        is_expired = expires_at < datetime.utcnow()
        is_conf = _is_confirmation(query)

        if is_expired and is_conf:
            conversation.pending_action = None
            self.db.commit()
            logger.info("[ConfirmationService] Pending expired + confirmation → expired")
            return PendingResolution(
                kind="expired",
                message="A operação expirou. Por favor, repita o pedido.",
            )

        if is_expired:
            # expirado + outra query: descarta silenciosamente
            conversation.pending_action = None
            self.db.commit()
            logger.info("[ConfirmationService] Pending expired + other query → discarded silently")
            return None

        if is_conf:
            logger.info(f"[ConfirmationService] Confirmation received for tool={raw['tool_name']}")
            return PendingResolution(
                kind="execute",
                pending=PendingConfirmation(
                    session_id=str(conversation.id),
                    tool_name=raw["tool_name"],
                    tool_args=raw["tool_args_pre_enrich"],
                    confirmation_prompt=raw["prompt"],
                    expires_at=expires_at,
                ),
            )

        # Usuário mudou de assunto → descarta pending
        conversation.pending_action = None
        self.db.commit()
        logger.info("[ConfirmationService] Pending discarded (user changed subject)")
        return PendingResolution(kind="discard")

    def clear(self, conversation) -> None:
        """Limpa pending. Chamado APÓS execução bem-sucedida retornar."""
        conversation.pending_action = None
        self.db.commit()
        logger.info("[ConfirmationService] Pending cleared after execution")
