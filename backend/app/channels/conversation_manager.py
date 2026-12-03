"""
ConversationManager - Gerenciador de conversas multicanal

Responsável por:
- Processar mensagens recebidas
- Gerenciar sessões de conversa (contato, histórico, horário, handoff)
- Verificar idempotência de webhooks (Redis)
- Enforçar quota diária do workspace (debit-first atômico)
- Delegar orquestração de IA ao QueryOrchestrator
- Salvar histórico
"""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.channel import Channel, ChannelStatus
from app.models.contact import Contact
from app.models.conversation import (
    Conversation, ConversationStatus, ConversationMessage,
    MessageDirection, MessageSender, MessageStatus
)
from app.models.ai_config import AIConfig
from app.channels.base import BaseChannelAdapter, ChannelMessage, ChannelResponse, ContentType

logger = logging.getLogger(__name__)

# Typing indicator dura até 25s na Meta API; renovamos a cada 20s
TYPING_REFRESH_INTERVAL = 20


class AIProcessingError(Exception):
    """Raised when the AI orchestrator fails to process a query."""
    pass


class ConversationManager:
    """
    Gerencia o fluxo de conversas em todos os canais.

    Fluxo:
    1. Recebe mensagem do webhook
    2. Identifica/cria contato
    3. Identifica/cria conversa
    4. Processa com IA
    5. Valida ações com ActionGuard
    6. Envia resposta
    7. Salva tudo no banco
    """

    def __init__(self, db: Session):
        self.db = db
    
    async def _keep_typing(
        self,
        adapter: BaseChannelAdapter,
        to: str,
        message_id: str,
        stop_event: asyncio.Event
    ):
        """Renova typing indicator periodicamente enquanto a IA processa."""
        while not stop_event.is_set():
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=TYPING_REFRESH_INTERVAL)
                break  # stop_event foi setado
            except asyncio.TimeoutError:
                pass  # timeout = hora de renovar
            if not stop_event.is_set():
                try:
                    await adapter.send_typing_indicator(to, message_id=message_id)
                except Exception:
                    pass  # não interromper por falha no typing
    async def process_inbound_message(
        self,
        channel: Channel,
        adapter: BaseChannelAdapter,
        message: ChannelMessage
    ) -> Optional[ChannelResponse]:
        """
        Processa uma mensagem recebida.

        Args:
            channel: Canal que recebeu a mensagem
            adapter: Adaptador do canal
            message: Mensagem normalizada

        Returns:
            Resposta a ser enviada (ou None se não responder)
        """
        logger.info(f"Processing message from {message.channel_identifier} on channel {channel.id}")

        try:
            # 1. Verificar se canal está ativo
            if channel.status != ChannelStatus.ACTIVE or not channel.auto_reply_enabled:
                logger.info(f"Channel {channel.id} is not active or auto-reply disabled")
                return None

            # 2. Verificar horário de atendimento
            if not self._is_within_operating_hours(channel):
                return ChannelResponse(
                    content=channel.out_of_hours_message or "Nosso atendimento está fechado no momento. Retornaremos em breve!"
                )

            quota_svc = self._get_quota_service()

            # --- Idempotency check (Redis SET NX) -------------------------
            # Must run before creating/flushing contact/conversation/messages.
            if message.message_id:
                is_dup = await quota_svc.is_duplicate(channel.id, message.message_id)
                if is_dup:
                    logger.info(
                        f"[ConversationManager] Duplicate webhook ignored: "
                        f"channel={channel.id} msg_id={message.message_id}"
                    )
                    return None

            # --- Fast cache check for exhausted quota ----------------------
            # Avoids creating DB rows when workspace is already blocked.
            cache_check = getattr(quota_svc, "check_limit_exceeded_cache", None)
            if callable(cache_check):
                cache_result = await cache_check(channel.workspace_id)
                if isinstance(cache_result, tuple) and len(cache_result) == 2:
                    is_limited, limit_msg = cache_result
                    if is_limited:
                        logger.info(
                            f"[ConversationManager] Quota fast-block for workspace {channel.workspace_id}"
                        )
                        return ChannelResponse(content=limit_msg)

            # 3. Obter ou criar contato
            contact = self._get_or_create_contact(
                workspace_id=channel.workspace_id,
                channel_type=channel.channel_type.value,
                channel_identifier=message.channel_identifier,
                name=message.sender_name
            )

            # 4. Obter ou criar conversa
            conversation = self._get_or_create_conversation(
                channel=channel,
                contact=contact
            )

            # 5. Salvar mensagem recebida
            inbound_msg = self._save_message(
                conversation=conversation,
                direction=MessageDirection.INBOUND,
                sender=MessageSender.CONTACT,
                content=message.content,
                content_type=message.content_type.value,
                provider_message_id=message.message_id
            )

            # 6.5 Onboarding para números desconhecidos (fallback para canais B2B sem owner flag)
            from app.channels.onboarding_service import OnboardingService
            onboarding = OnboardingService(self.db)
            if onboarding.is_onboarding_needed(contact):
                response = await onboarding.process_step(contact, message)
                self.db.commit()
                return response

            # --- Pre-checks before touching quota -------------------------

            # Fetch ai_config early to short-circuit non-AI paths WITHOUT
            # consuming quota (AI disabled, handoff).
            ai_config = self.db.query(AIConfig).filter(
                AIConfig.workspace_id == channel.workspace_id
            ).first()

            if not ai_config or not ai_config.is_enabled:
                return ChannelResponse(content="Recebemos sua mensagem! Retornaremos em breve.")

            if self._should_handoff(message.content, ai_config):
                conversation.status = ConversationStatus.WAITING_HUMAN
                self.db.commit()
                return ChannelResponse(
                    content=ai_config.handoff_message or "Um momento, vou transferir para nossa equipe!"
                )

            # --- Quota reserve (debit-first) ------------------------------
            can_proceed, quota_msg = await quota_svc.try_reserve_quota(channel.workspace_id)
            if not can_proceed:
                logger.info(
                    f"[ConversationManager] Quota exceeded for workspace {channel.workspace_id}"
                )
                return ChannelResponse(content=quota_msg)
            
            # 7. Marcar como lido + typing indicator + emoji reaction
            # send_typing_indicator já inclui mark_as_read na Meta Cloud API v23+
            try:
                typing_sent = await adapter.send_typing_indicator(
                    message.channel_identifier, message_id=message.message_id
                )
                if not typing_sent:
                    await adapter.mark_as_read(message.message_id)
            except Exception as e:
                logger.warning(f"Failed to send typing indicator: {e}")
            
            # Emoji reaction 👀 para sinalizar que a mensagem foi recebida
            try:
                await adapter.send_reaction(
                    message.channel_identifier, message.message_id, "👀"
                )
            except Exception:
                pass  # não bloquear por falha na reaction

            ai_failed = False
            
            # 8. Processar com IA (com refresh automático do typing a cada 20s)
            stop_typing = asyncio.Event()
            typing_task = asyncio.create_task(
                self._keep_typing(adapter, message.channel_identifier, message.message_id, stop_typing)
            )
            try:
                response = await self._process_with_ai(
                    channel=channel,
                    conversation=conversation,
                    contact=contact,
                    message=message,
                    ai_config=ai_config,
                )
            except AIProcessingError as e:
                logger.exception(f"[ConversationManager] AI processing error: {e}")
                ai_failed = True
                response = ChannelResponse(
                    content=ai_config.fallback_message or "Vou verificar e retorno em breve!"
                )
            finally:
                stop_typing.set()
                typing_task.cancel()
                try:
                    await typing_task
                except asyncio.CancelledError:
                    pass

            # Refund quota on AI failure
            if ai_failed:
                await quota_svc.refund_quota(channel.workspace_id)

            # 8. Salvar resposta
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
                    # Get the workspace user again for the trace
                    workspace_user = self._get_workspace_user(channel.workspace_id)
                    from app.services.trace_logger import log_trace_background
                    asyncio.create_task(
                        log_trace_background(
                            result=result_obj,
                            user_id=workspace_user.id if workspace_user else None,
                            query=message.content,
                            contact_id=contact.id,
                            channel_id=channel.id,
                            conversation_id=conversation.id,
                            is_owner_channel=False,
                            inbound_message_id=inbound_msg.id,
                            outbound_message_id=outbound_msg.id,
                        )
                    )

            # 9. Atualizar estatísticas
            self._update_stats(contact, conversation)

            self.db.commit()

            return response

        except Exception as e:
            logger.exception(f"Error processing message: {e}")
            self.db.rollback()

            # Retornar mensagem de erro amigável
            return ChannelResponse(
                content="Desculpe, tive um problema ao processar sua mensagem. Por favor, tente novamente."
            )

    def _is_within_operating_hours(self, channel: Channel) -> bool:
        """Verifica se está dentro do horário de atendimento."""
        if not channel.operating_hours_enabled:
            return True

        hours = channel.operating_hours or {}
        if not hours:
            return True

        try:
            import pytz
            from datetime import time

            tz_name = hours.get("timezone", "America/Sao_Paulo")
            tz = pytz.timezone(tz_name)
            now = datetime.now(tz)

            start = time.fromisoformat(hours.get("start", "00:00"))
            end = time.fromisoformat(hours.get("end", "23:59"))

            current_time = now.time()
            return start <= current_time <= end
        except Exception:
            return True  # Em caso de erro, permite

    def _get_or_create_contact(
        self,
        workspace_id: int,
        channel_type: str,
        channel_identifier: str,
        name: Optional[str] = None
    ) -> Contact:
        """Obtém ou cria um contato."""
        contact = self.db.query(Contact).filter(
            Contact.workspace_id == workspace_id,
            Contact.channel_type == channel_type,
            Contact.channel_identifier == channel_identifier
        ).first()

        if contact:
            # Atualizar nome se veio novo
            if name and not contact.name:
                contact.name = name
            contact.last_contact_at = datetime.utcnow()
            return contact

        # Criar novo contato
        contact = Contact(
            workspace_id=workspace_id,
            channel_type=channel_type,
            channel_identifier=channel_identifier,
            name=name,
            first_contact_at=datetime.utcnow(),
            last_contact_at=datetime.utcnow()
        )
        self.db.add(contact)
        self.db.flush()

        return contact

    def _get_or_create_conversation(
        self,
        channel: Channel,
        contact: Contact,
        session_hours: int = 24
    ) -> Conversation:
        """Obtém conversa ativa ou cria nova."""

        # Buscar conversa ativa recente
        cutoff = datetime.utcnow() - timedelta(hours=session_hours)

        conversation = self.db.query(Conversation).filter(
            Conversation.channel_id == channel.id,
            Conversation.contact_id == contact.id,
            Conversation.status.in_([ConversationStatus.ACTIVE, ConversationStatus.WAITING_REPLY]),
            Conversation.last_message_at >= cutoff
        ).first()

        if conversation:
            conversation.last_message_at = datetime.utcnow()
            conversation.refresh_session(session_hours)
            return conversation

        # Criar nova conversa
        conversation = Conversation(
            workspace_id=channel.workspace_id,
            channel_id=channel.id,
            contact_id=contact.id,
            status=ConversationStatus.ACTIVE,
            started_at=datetime.utcnow(),
            last_message_at=datetime.utcnow()
        )
        conversation.refresh_session(session_hours)

        self.db.add(conversation)
        self.db.flush()

        # Atualizar contador do contato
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
        ai_metadata: Optional[Dict] = None
    ) -> ConversationMessage:
        """Salva uma mensagem no histórico."""
        message = ConversationMessage(
            conversation_id=conversation.id,
            channel_id=conversation.channel_id,
            direction=direction,
            sender=sender,
            content=content,
            content_type=content_type,
            provider_message_id=provider_message_id,
            status=MessageStatus.DELIVERED if direction == MessageDirection.INBOUND else MessageStatus.SENT,
            ai_metadata=ai_metadata
        )

        self.db.add(message)
        self.db.flush()

        # Atualizar contadores
        conversation.message_count = (conversation.message_count or 0) + 1
        if sender == MessageSender.AI:
            conversation.ai_message_count = (conversation.ai_message_count or 0) + 1
        elif sender == MessageSender.HUMAN:
            conversation.human_message_count = (conversation.human_message_count or 0) + 1

        return message

    async def _process_with_ai(
        self,
        channel: Channel,
        conversation: Conversation,
        contact: Contact,
        message: ChannelMessage,
        ai_config: Optional[AIConfig] = None,
    ) -> Optional[ChannelResponse]:
        """
        Delega orquestração de IA ao QueryOrchestrator.

        Raises:
            AIProcessingError: when the orchestrator fails, so the caller can refund quota.
        """
        if ai_config is None:
            ai_config = self.db.query(AIConfig).filter(
                AIConfig.workspace_id == channel.workspace_id
            ).first()

        if not ai_config or not ai_config.is_enabled:
            return ChannelResponse(content="Recebemos sua mensagem! Retornaremos em breve.")

        if self._should_handoff(message.content, ai_config):
            conversation.status = ConversationStatus.WAITING_HUMAN
            return ChannelResponse(
                content=ai_config.handoff_message or "Um momento, vou transferir para nossa equipe!"
            )

        workspace_user = self._get_workspace_user(channel.workspace_id)
        if not workspace_user:
            logger.warning(f"[ConversationManager] No workspace user for workspace {channel.workspace_id}")
            raise AIProcessingError("No workspace user found")

        channel_tz = (channel.operating_hours or {}).get("timezone") if isinstance(channel.operating_hours, dict) else None
        knowledge_context = self._get_knowledge_context(channel, message)
        history = self._build_history(conversation)

        try:
            orchestrator = self._get_orchestrator(ai_config=ai_config)
            result = await orchestrator.process_query_verified(
                user=workspace_user,
                query=message.content,
                conversation_history=history,
                knowledge_context=knowledge_context or None,
                timezone=channel_tz,
                conversation_id=conversation.id,
            )
            if getattr(result, "is_failed", False):
                raise AIProcessingError("LLM/orchestrator failed")

            # We will save the trace asynchronously outside this block so we don't block the event loop.
            response = ChannelResponse(content=result.content)
            from app.services.trace_logger import TraceLogger
            response.metadata["ai_metadata"] = TraceLogger.build_ai_metadata(result, None)
            response.metadata["_result_obj"] = result
            return response
        except AIProcessingError:
            raise
        except Exception as e:
            logger.exception(f"[ConversationManager] Error calling orchestrator: {e}")
            raise AIProcessingError(str(e)) from e

    # --- Helpers de canal (contexto, histórico, routing) ---

    def _should_handoff(self, content: str, ai_config: AIConfig) -> bool:
        """Verifica se deve fazer handoff para humano."""
        keywords = ai_config.handoff_keywords or []
        content_lower = content.lower()
        for keyword in keywords:
            if keyword.lower() in content_lower:
                return True
        return False

    def _build_history(self, conversation: Conversation) -> List[Dict[str, Any]]:
        """Busca histórico da conversa para o QueryOrchestrator."""
        from app.services.history import fetch_conversation_history
        return fetch_conversation_history(self.db, conversation.id)

    def _get_knowledge_context(self, channel: Channel, message: ChannelMessage) -> str:
        """Busca contexto da base de conhecimento do workspace."""
        try:
            from app.services.knowledge_search import get_knowledge_context
            return get_knowledge_context(self.db, channel.workspace_id, message.content)
        except Exception as e:
            logger.exception(f"[ConversationManager] Error fetching knowledge context: {e}")
            return ""

    def _get_workspace_user(self, workspace_id: int):
        """Resolve o usuário principal (OWNER) do workspace para lookup de credenciais."""
        from app.models.workspace import WorkspaceMember
        member = (
            self.db.query(WorkspaceMember)
            .filter(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.is_active == True,
            )
            .order_by(WorkspaceMember.role)
            .first()
        )
        return member.user if member else None

    def _get_orchestrator(self, ai_config=None):
        """Cria QueryOrchestrator com o db session atual.

        Args:
            ai_config: AIConfig do workspace. Se fornecido, usa ai_config.temperature
                       e ai_config.max_tokens como overrides do LoopConfig por workspace.
        """
        from app.orchestrator.query_orchestrator import QueryOrchestrator
        from app.orchestrator.agentic_loop import LoopConfig
        from app.llm.factory import LLMFactory
        from app.core.config import settings
        from app.agents.registry import get_agent_registry

        try:
            from app.llm.factory import LLMWithFallback
            providers = LLMFactory.get_fallback_order(settings)
            llm = LLMWithFallback(settings) if len(providers) > 1 else LLMFactory.create_from_config(settings)
        except Exception:
            llm = LLMFactory.create_from_config(settings)

        loop_config = LoopConfig(
            temperature=ai_config.temperature if ai_config else settings.DEFAULT_LLM_TEMPERATURE,
            max_tokens=ai_config.max_tokens if ai_config and ai_config.max_tokens else 4000,
        )

        return QueryOrchestrator(
            llm_provider=llm,
            agent_registry=get_agent_registry(),
            db=self.db,
            loop_config=loop_config,
        )

    def _get_quota_service(self):
        """Cria QuotaService com o db session atual."""
        from app.services.quota_service import get_quota_service
        return get_quota_service(self.db)

    def _update_stats(self, contact: Contact, conversation: Conversation):
        """Atualiza estatísticas do contato e conversa."""
        contact.total_messages = (contact.total_messages or 0) + 1
        contact.last_contact_at = datetime.utcnow()
