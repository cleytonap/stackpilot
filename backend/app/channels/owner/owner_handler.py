"""
OwnerBotHandler — Gerencia o canal WhatsApp próprio do StackPilot

Este módulo cuida das mensagens que chegam no número do StackPilot
(+5511999990000). Quem manda são os *donos de PME* — nossos clientes.

Diferença fundamental vs ConversationManager (B2B):
- ConversationManager usa `channel.workspace_id` para resolver credenciais
  (correto para B2B: workspace do cliente tem as credenciais do cliente).
- OwnerBotHandler usa `contact.user_id` (o próprio empresário que escreveu),
  pois o canal owner pertence ao workspace do StackPilot, não do empresário.

Fluxo:
1. Verificar se número precisa de onboarding (sem user_id)
2. Se sim → OnboardingService
3. Se não → Typing indicator + Emoji reaction + QueryOrchestrator com o
   user correto (o empresário, via contact.user_id)
"""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.channel import Channel, ChannelStatus
from app.models.contact import Contact
from app.models.conversation import (
    Conversation, ConversationStatus, ConversationMessage,
    MessageDirection, MessageSender, MessageStatus
)
from app.channels.base import BaseChannelAdapter, ChannelMessage, ChannelResponse

logger = logging.getLogger(__name__)

# Typing indicator dura até 25s na Meta API; renovamos a cada 20s
TYPING_REFRESH_INTERVAL = 20


class OwnerBotHandler:
    """
    Handler para o canal WhatsApp do StackPilot (owner-facing bot).

    Recebe mensagens de SME owners e:
    - Guia pelo onboarding se for número novo
    - Processa consultas de IA usando as credenciais DO PRÓPRIO EMPRESÁRIO
      (não as do workspace do canal, que é o workspace admin do StackPilot)
    """

    def __init__(self, db: Session):
        self.db = db

    async def process_message(
        self,
        channel: Channel,
        adapter: BaseChannelAdapter,
        message: ChannelMessage
    ) -> Optional[ChannelResponse]:
        """
        Processa uma mensagem recebida no canal owner.

        Returns:
            ChannelResponse a ser enviado, ou None.
        """
        logger.info(
            f"[OwnerBot] Message from {message.channel_identifier} "
            f"(channel {channel.id})"
        )

        try:
            # 1. Canal precisa estar ativo
            if channel.status != ChannelStatus.ACTIVE or not channel.auto_reply_enabled:
                logger.info(f"[OwnerBot] Channel {channel.id} inactive or auto-reply off")
                return None

            # 1b. Idempotency check (Redis SET NX) — must run before any DB mutation
            if message.message_id:
                quota_svc = self._get_quota_service()
                is_dup = await quota_svc.is_duplicate(channel.id, message.message_id)
                if is_dup:
                    logger.info(
                        f"[OwnerBot] Duplicate webhook ignored: "
                        f"channel={channel.id} msg_id={message.message_id}"
                    )
                    return None

            # 2. Obter ou criar contato (workspace_id do canal = workspace admin)
            contact = self._get_or_create_contact(
                workspace_id=channel.workspace_id,
                channel_identifier=message.channel_identifier,
                name=message.sender_name,
                first_message=message.content,
            )

            # 3. Verificar se precisa de onboarding
            from app.channels.onboarding_service import OnboardingService
            onboarding = OnboardingService(self.db)
            if onboarding.is_onboarding_needed(contact):
                # Typing indicator no onboarding: marca como lido e mostra "digitando"
                try:
                    await adapter.send_typing_indicator(
                        message.channel_identifier, message_id=message.message_id
                    )
                except Exception as e:
                    logger.warning(f"[OwnerBot] Typing indicator (onboarding) failed: {e}")
                response = await onboarding.process_step(contact, message)
                self.db.commit()
                return response

            # 4. Onboarding completo

            # 4a. Verificar se é resposta de feedback pendente
            feedback_response = await self._maybe_handle_feedback(contact, message)
            if feedback_response:
                self.db.commit()
                return feedback_response

            # 4b. Obter ou criar conversa
            conversation = self._get_or_create_conversation(channel, contact)

            # 4b. Salvar mensagem recebida
            inbound_msg = self._save_message(
                conversation=conversation,
                direction=MessageDirection.INBOUND,
                sender=MessageSender.CONTACT,
                content=message.content,
                content_type=message.content_type.value,
                provider_message_id=message.message_id,
            )

            # 4c. Typing indicator (mark as read + show typing)
            # A reação 👀 é enviada em webhooks.py APÓS a resposta da IA,
            # para não limpar o typing indicator prematuramente.
            try:
                typing_sent = await adapter.send_typing_indicator(
                    message.channel_identifier, message_id=message.message_id
                )
                if not typing_sent:
                    await adapter.mark_as_read(message.message_id)
            except Exception as e:
                logger.warning(f"[OwnerBot] Typing indicator failed: {e}")

            # 4d. Processar com IA (com refresh automático do typing)
            stop_typing = asyncio.Event()
            typing_task = asyncio.create_task(
                self._keep_typing(
                    adapter, message.channel_identifier, message.message_id, stop_typing
                )
            )
            try:
                response = await self._process_with_ai(contact, conversation, message)
            finally:
                stop_typing.set()
                typing_task.cancel()
                try:
                    await typing_task
                except asyncio.CancelledError:
                    pass

            # 4f. Sinalizar que resposta veio da IA (para enviar 👀 no webhooks.py)
            if response:
                response.metadata["send_reaction"] = True

            # 4g. Salvar resposta
            if response:
                ai_meta = response.metadata.get("ai_metadata") if response.metadata else None
                outbound_msg = self._save_message(
                    conversation=conversation,
                    direction=MessageDirection.OUTBOUND,
                    sender=MessageSender.AI,
                    content=response.content,
                    content_type=response.content_type.value,
                    ai_metadata=ai_meta,
                )

                # Execute background tracing
                result_obj = response.metadata.pop("_result_obj", None) if response.metadata else None
                if result_obj:
                    from app.services.trace_logger import log_trace_background
                    asyncio.create_task(
                        log_trace_background(
                            result=result_obj,
                            user_id=contact.user_id,
                            query=message.content,
                            contact_id=contact.id,
                            channel_id=conversation.channel_id,
                            conversation_id=conversation.id,
                            is_owner_channel=True,
                            inbound_message_id=inbound_msg.id,
                            outbound_message_id=outbound_msg.id,
                        )
                    )

            # 4i. Atualizar estatísticas
            contact.total_messages = (contact.total_messages or 0) + 1
            contact.last_contact_at = datetime.utcnow()

            # 4i. Analytics: message_sent
            if response:
                from app.services.analytics import get_analytics
                get_analytics().track(
                    "message_sent",
                    user_id=str(contact.user_id or contact.channel_identifier),
                )

            self.db.commit()

            # 4j. Agendar pedido de feedback após inatividade (se elegível)
            if response and contact.user_id and self._is_feedback_eligible(contact):
                asyncio.create_task(
                    _send_delayed_feedback(
                        contact_id=contact.id,
                        channel_identifier=contact.channel_identifier,
                        delay_minutes=self.FEEDBACK_DELAY_MINUTES,
                    )
                )

            return response

        except Exception as e:
            logger.exception(f"[OwnerBot] Error processing message: {e}")
            self.db.rollback()
            return ChannelResponse(
                content="Desculpe, tive um problema ao processar sua mensagem. Tente novamente!"
            )

    async def _keep_typing(
        self,
        adapter: BaseChannelAdapter,
        to: str,
        message_id: str,
        stop_event: asyncio.Event,
    ):
        """Renova typing indicator a cada 20s enquanto a IA processa."""
        while not stop_event.is_set():
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=TYPING_REFRESH_INTERVAL)
                break
            except asyncio.TimeoutError:
                pass
            if not stop_event.is_set():
                try:
                    await adapter.send_typing_indicator(to, message_id=message_id)
                except Exception:
                    pass

    async def _process_with_ai(
        self,
        contact: Contact,
        conversation: Conversation,
        message: ChannelMessage,
    ) -> Optional[ChannelResponse]:
        """
        Processa com QueryOrchestrator usando as credenciais DO EMPRESÁRIO.

        Diferença crítica vs ConversationManager: aqui usamos `contact.user_id`
        para buscar o usuário — não `channel.workspace_id` (que seria o admin).
        """
        if not contact.user_id:
            logger.warning("[OwnerBot] contact has no user_id after onboarding — skipping AI")
            return ChannelResponse(
                content="Sua conta ainda está sendo configurada. Tente novamente em instantes!"
            )

        from app.models.user import User
        user = self.db.query(User).filter(User.id == contact.user_id).first()
        if not user:
            logger.error(f"[OwnerBot] User {contact.user_id} not found")
            return ChannelResponse(
                content="Não consegui identificar sua conta. Entre em contato com o suporte."
            )

        history = self._build_history(conversation)

        try:
            orchestrator = self._get_orchestrator()
            result = await orchestrator.process_query_verified(
                user=user,
                query=message.content,
                conversation_history=history,
                knowledge_context=None,
                timezone="America/Sao_Paulo",
                conversation_id=conversation.id,
            )

            from app.services.trace_logger import TraceLogger
            response = ChannelResponse(content=result.content)
            response.metadata["ai_metadata"] = TraceLogger.build_ai_metadata(result, None)
            
            # Note: We do NOT insert the trace_id here. 
            # We will save the trace asynchronously outside this block so we don't block the event loop.
            response.metadata["_result_obj"] = result  # Pass the result to the caller to log it in background
            return response
        except Exception as e:
            logger.exception(f"[OwnerBot] Orchestrator error: {e}")
            return ChannelResponse(
                content="Não consegui processar sua pergunta agora. Tente novamente em instantes!"
            )

    @staticmethod
    def _parse_signup_source(message: Optional[str]) -> str:
        """Extract acquisition channel from the first WhatsApp message."""
        if not message:
            return "direct"
        text = message.lower()
        if "site" in text:
            return "site"
        if "instagram" in text:
            return "instagram"
        if "linkedin" in text:
            return "linkedin"
        if "indicad" in text:          # "indicado", "indicação"
            return "indicacao"
        return "direct"

    def _get_or_create_contact(
        self,
        workspace_id: int,
        channel_identifier: str,
        name: Optional[str] = None,
        first_message: Optional[str] = None,
    ) -> Contact:
        contact = self.db.query(Contact).filter(
            Contact.workspace_id == workspace_id,
            Contact.channel_type == "whatsapp",
            Contact.channel_identifier == channel_identifier,
        ).first()

        if contact:
            if name and not contact.name:
                contact.name = name
            contact.last_contact_at = datetime.utcnow()

            # Contato sem user_id entrando no funil: disparar contact_created
            # apenas na primeira mensagem (onboarding_state inexistente ou "new")
            if not contact.user_id and first_message:
                data = contact.collected_data or {}
                state = data.get("onboarding_state", "new")
                if state == "new":
                    contact.signup_source = self._parse_signup_source(first_message)
                    contact.first_contact_at = contact.first_contact_at or datetime.utcnow()

                    from app.services.analytics import get_analytics
                    get_analytics().track(
                        "contact_created",
                        user_id=str(channel_identifier),
                        properties={"signup_source": contact.signup_source, "channel_type": "whatsapp"},
                    )

            return contact

        signup_source = self._parse_signup_source(first_message)

        contact = Contact(
            workspace_id=workspace_id,
            channel_type="whatsapp",
            channel_identifier=channel_identifier,
            name=name,
            first_contact_at=datetime.utcnow(),
            last_contact_at=datetime.utcnow(),
            signup_source=signup_source,
        )
        self.db.add(contact)
        self.db.flush()

        # Analytics: new contact created
        from app.services.analytics import get_analytics
        get_analytics().track(
            "contact_created",
            user_id=str(channel_identifier),
            properties={"signup_source": signup_source, "channel_type": "whatsapp"},
        )

        return contact

    def _get_or_create_conversation(
        self,
        channel: Channel,
        contact: Contact,
        session_hours: int = 24,
    ) -> Conversation:
        cutoff = datetime.utcnow() - timedelta(hours=session_hours)
        conversation = self.db.query(Conversation).filter(
            Conversation.channel_id == channel.id,
            Conversation.contact_id == contact.id,
            Conversation.status.in_([ConversationStatus.ACTIVE, ConversationStatus.WAITING_REPLY]),
            Conversation.last_message_at >= cutoff,
        ).first()

        if conversation:
            conversation.last_message_at = datetime.utcnow()
            conversation.refresh_session(session_hours)
            return conversation

        conversation = Conversation(
            workspace_id=channel.workspace_id,
            channel_id=channel.id,
            contact_id=contact.id,
            status=ConversationStatus.ACTIVE,
            started_at=datetime.utcnow(),
            last_message_at=datetime.utcnow(),
        )
        conversation.refresh_session(session_hours)
        self.db.add(conversation)
        self.db.flush()
        contact.total_conversations = (contact.total_conversations or 0) + 1
        return conversation

    def _save_message(
        self,
        conversation: Conversation,
        direction: MessageDirection,
        sender: MessageSender,
        content: str,
        content_type: str = "text",
        provider_message_id: Optional[str] = None,
        ai_metadata: Optional[Dict[str, Any]] = None,
    ) -> ConversationMessage:
        msg = ConversationMessage(
            conversation_id=conversation.id,
            channel_id=conversation.channel_id,
            direction=direction,
            sender=sender,
            content=content,
            content_type=content_type,
            provider_message_id=provider_message_id,
            status=MessageStatus.DELIVERED if direction == MessageDirection.INBOUND else MessageStatus.SENT,
            ai_metadata=ai_metadata,
        )
        self.db.add(msg)
        self.db.flush()
        conversation.message_count = (conversation.message_count or 0) + 1
        if sender == MessageSender.AI:
            conversation.ai_message_count = (conversation.ai_message_count or 0) + 1
        return msg

    def _build_history(self, conversation: Conversation) -> List[Dict[str, Any]]:
        from app.services.history import fetch_conversation_history
        return fetch_conversation_history(self.db, conversation.id)

    def _get_quota_service(self):
        """Cria QuotaService com o db session atual."""
        from app.services.quota_service import get_quota_service
        return get_quota_service(self.db)

    def _get_orchestrator(self):
        from app.orchestrator.query_orchestrator import QueryOrchestrator
        from app.llm.factory import LLMFactory
        from app.core.config import settings
        from app.agents.registry import get_agent_registry

        try:
            from app.llm.factory import LLMWithFallback
            providers = LLMFactory.get_fallback_order(settings)
            llm = LLMWithFallback(settings) if len(providers) > 1 else LLMFactory.create_from_config(settings)
        except Exception:
            llm = LLMFactory.create_from_config(settings)

        return QueryOrchestrator(
            llm_provider=llm,
            agent_registry=get_agent_registry(),
            db=self.db,
        )

    # ------------------------------------------------------------------
    # Feedback proativo
    # ------------------------------------------------------------------

    # Envia mensagem separada após N minutos de inatividade.
    # Condições: mínimo de mensagens + cooldown entre perguntas.
    FEEDBACK_MIN_MESSAGES = 5
    FEEDBACK_DELAY_MINUTES = 30
    FEEDBACK_COOLDOWN_DAYS = 14

    FEEDBACK_QUESTION = (
        "💬 Ei! Antes que eu esqueça — de *1 a 5*, como está sendo sua experiência "
        "com o StackPilot até agora?\n\n"
        "_(Responda só o número, ou adicione um comentário se quiser)_"
    )

    FEEDBACK_THANKS = (
        "Obrigado pelo feedback! 🙏\n"
        "Se quiser detalhar mais alguma coisa, é só mandar a qualquer momento "
        "dizendo *feedback* seguido da sua mensagem."
    )

    async def _maybe_handle_feedback(
        self, contact: Contact, message: ChannelMessage
    ) -> Optional[ChannelResponse]:
        """Processa resposta de feedback pendente ou feedback espontâneo."""
        text = (message.content or "").strip()
        data = contact.collected_data or {}

        # 1. Resposta a pedido proativo pendente
        if data.get("feedback_pending"):
            rating = self._extract_rating(text)
            if rating:
                comment = text[1:].strip() if len(text) > 1 else None
                await self._save_feedback(contact, rating, comment, trigger="proactive")
                return ChannelResponse(content=self.FEEDBACK_THANKS)
            # Não respondeu com número — limpar pendência e processar normalmente
            self._clear_feedback_pending(contact)
            return None

        # 2. Feedback espontâneo: "feedback 5 muito bom!"
        if text.lower().startswith("feedback"):
            rest = text[8:].strip()
            rating = self._extract_rating(rest)
            if rating:
                comment = rest[1:].strip() if len(rest) > 1 else None
                await self._save_feedback(contact, rating, comment, trigger="user_initiated")
                return ChannelResponse(content=self.FEEDBACK_THANKS)

        return None

    def _is_feedback_eligible(self, contact: Contact) -> bool:
        """Verifica se o contato é elegível para receber pedido de feedback."""
        data = contact.collected_data or {}

        if data.get("feedback_pending"):
            return False

        # Mínimo de mensagens (usuário já experimentou valor)
        if (contact.total_messages or 0) < self.FEEDBACK_MIN_MESSAGES:
            return False

        # Cooldown: não perguntar se já deu feedback ou foi perguntado recentemente
        for ts_key in ("last_feedback_at", "feedback_asked_at"):
            ts_val = data.get(ts_key)
            if ts_val:
                try:
                    if (datetime.utcnow() - datetime.fromisoformat(ts_val)).days < self.FEEDBACK_COOLDOWN_DAYS:
                        return False
                except Exception:
                    pass

        return True

    async def _save_feedback(
        self,
        contact: Contact,
        rating: int,
        comment: Optional[str],
        trigger: str,
    ) -> None:
        """Persiste feedback no BD, envia para analytics e Slack."""
        from app.services.feedback_service import FeedbackService

        service = FeedbackService(self.db)
        await service.record_feedback(
            contact_id=contact.id,
            user_id=contact.user_id,
            rating=rating,
            comment=comment,
            user_name=contact.get_display_name(),
            trigger=trigger,
        )

        data = dict(contact.collected_data or {})
        data["feedback_pending"] = False
        data["last_feedback_at"] = datetime.utcnow().isoformat()
        contact.collected_data = data
        from sqlalchemy.orm.attributes import flag_modified
        flag_modified(contact, "collected_data")

    def _clear_feedback_pending(self, contact: Contact) -> None:
        data = dict(contact.collected_data or {})
        data["feedback_pending"] = False
        contact.collected_data = data
        from sqlalchemy.orm.attributes import flag_modified
        flag_modified(contact, "collected_data")

    @staticmethod
    def _extract_rating(text: str) -> Optional[int]:
        """Extrai nota 1-5 do início do texto."""
        if not text:
            return None
        first_char = text[0]
        if first_char.isdigit() and 1 <= int(first_char) <= 5:
            return int(first_char)
        return None


# ------------------------------------------------------------------
# Background task: feedback com delay (fora da classe)
# ------------------------------------------------------------------

async def _send_delayed_feedback(
    contact_id: int,
    channel_identifier: str,
    delay_minutes: int = 30,
) -> None:
    """Aguarda N minutos e envia pedido de feedback se o usuário ficou inativo.

    Roda como background task com DB session própria (padrão connect.py).
    Se o usuário mandou outra mensagem nesse intervalo, cancela o envio.
    """
    await asyncio.sleep(delay_minutes * 60)

    from app.db.session import SessionLocal
    from app.models.channel import Channel
    from app.api.v1.endpoints.webhooks import get_adapter_for_channel
    from sqlalchemy.orm.attributes import flag_modified

    db = SessionLocal()
    try:
        contact = db.query(Contact).filter(Contact.id == contact_id).first()
        if not contact or not contact.user_id:
            return

        # Se o usuário mandou mensagem durante o delay, cancelar
        if contact.last_contact_at:
            minutes_since_last = (datetime.utcnow() - contact.last_contact_at).total_seconds() / 60
            if minutes_since_last < delay_minutes - 1:  # margem de 1min
                logger.debug(f"[Feedback] Contact {contact_id} active during delay — skipping")
                return

        data = contact.collected_data or {}
        if data.get("feedback_pending"):
            return

        # Buscar canal owner e adapter
        owner_channel = db.query(Channel).filter(Channel.is_owner_channel == True).first()
        if not owner_channel:
            return

        adapter = get_adapter_for_channel(owner_channel, db)
        if not adapter:
            return

        # Marcar como pendente ANTES de enviar
        data_copy = dict(data)
        data_copy["feedback_pending"] = True
        data_copy["feedback_asked_at"] = datetime.utcnow().isoformat()
        contact.collected_data = data_copy
        flag_modified(contact, "collected_data")
        db.commit()

        # Enviar mensagem
        await adapter.send_message(
            to=channel_identifier,
            response=ChannelResponse(content=OwnerBotHandler.FEEDBACK_QUESTION),
        )

        logger.info(f"[Feedback] Sent delayed feedback request to contact {contact_id}")

    except Exception as e:
        logger.error(f"[Feedback] Failed to send delayed feedback: {e}")
        db.rollback()
    finally:
        db.close()
