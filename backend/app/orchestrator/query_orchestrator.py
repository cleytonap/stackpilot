"""
Query Orchestrator - Coordinates LLM + API Agents

This module orchestrates the flow: User Query → LLM → Agent Actions → Response

Architecture (after refactoring):
- QueryOrchestrator: Entry point, builds context, coordinates components
- AgenticLoop: Handles multi-turn tool calling with retry and loop detection
- ToolExecutor: Executes tool calls via agents with provenance tracking
"""


import logging
import time
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.agents.registry import AgentRegistry
from app.core.config import settings
from app.llm.base import BaseLLMProvider, LLMMessage
from app.models.api_credential import APICredential
from app.models.user import User
from app.orchestrator.agentic_loop import AgenticLoop, LoopConfig
from app.orchestrator.tool_executor import ToolExecutor
from app.orchestrator.verified_response import VerifiedResponse, create_verified_response
from app.verification.data_provenance import DataProvenance
from app.verification.grounding_guard import (
    FALLBACK_MESSAGE,
    REPROMPT_INSTRUCTION,
    GroundingGuard,
)

logger = logging.getLogger(__name__)

_GROUNDING_GUARD = GroundingGuard(enforcement=settings.GROUNDING_ENFORCEMENT)


class QueryOrchestrator:
    """
    Orchestrates the flow: User Query → LLM → Agent Actions → Response

    This is the brain of StackPilot that:
    1. Converts user query to LLM messages
    2. Provides available tools (agent capabilities) to LLM
    3. Delegates tool execution to AgenticLoop
    4. Returns verified response with provenance
    """

    def __init__(
        self,
        llm_provider: BaseLLMProvider,
        agent_registry: AgentRegistry,
        db: Session,
        loop_config: Optional[LoopConfig] = None
    ):
        """
        Initialize the QueryOrchestrator.

        Args:
            llm_provider: LLM provider for generating responses
            agent_registry: Registry of available agents
            db: Database session for credential lookup
            loop_config: Configuration for the agentic loop (optional)
        """
        self.llm = llm_provider
        self.registry = agent_registry
        self.db = db

        # Initialize components
        self.tool_executor = ToolExecutor(agent_registry, db)
        self.agentic_loop = AgenticLoop(
            llm=llm_provider,
            tool_executor=self.tool_executor,
            config=loop_config or LoopConfig()
        )

    async def process_query(
        self,
        user: User,
        query: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        *,
        knowledge_context: Optional[str] = None,
        timezone: Optional[str] = None,
    ) -> str:
        """
        Process a user query end-to-end.

        This is the simple version that returns just the text response.
        For full provenance tracking, use process_query_verified.

        Args:
            user: Current user
            query: User's question in Portuguese
            conversation_history: Previous messages for context
            knowledge_context: Optional knowledge base context to include in prompt
            timezone: Optional IANA timezone string for datetime injection

        Returns:
            Final response in Portuguese
        """
        result = await self.process_query_verified(
            user, query, conversation_history,
            knowledge_context=knowledge_context,
            timezone=timezone,
        )
        return result.content

    async def process_query_verified(
        self,
        user: User,
        query: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        *,
        knowledge_context: Optional[str] = None,
        timezone: Optional[str] = None,
        conversation_id: Optional[int] = None,
    ) -> VerifiedResponse:
        """
        Process a user query with full data provenance tracking.

        Uses the AgenticLoop for multi-turn tool calling with:
        - Retry logic for transient LLM failures
        - Loop detection to prevent infinite loops
        - Configurable max rounds
        - Full trace and provenance tracking

        Args:
            user: Current user
            query: User's question in Portuguese
            conversation_history: Previous messages for context
            knowledge_context: Optional knowledge base context to include in prompt
            timezone: Optional IANA timezone string for datetime injection
            conversation_id: ID da Conversation para HITL (WhatsApp/owner bot).
                Quando fornecido, ConfirmationService gerencia pending actions.

        Returns:
            VerifiedResponse with content and provenance metadata
        """
        start_time = time.time()

        conversation = (
            self._load_conversation(conversation_id)
            if conversation_id is not None else None
        )

        # Pre-pipeline: HITL check para canais com Conversation persistida
        if conversation is not None:
            hitl_response = await self._handle_hitl_pre_check(
                user=user,
                query=query,
                conversation=conversation,
                conversation_history=conversation_history,
                knowledge_context=knowledge_context,
                timezone=timezone,
                start_time=start_time,
            )
            if hitl_response is not None:
                return hitl_response

        # Build trace with user query as first step
        trace: List[Dict[str, Any]] = [
            {"step": 1, "type": "user_query", "content": query}
        ]

        # 1. Build conversation context
        messages = self._build_messages(
            query, user, conversation_history,
            knowledge_context=knowledge_context,
            timezone=timezone,
        )

        # 2. Get available tools based on user's credentials
        tools = self._get_available_tools(user)

        # 3. Run the agentic loop
        self.tool_executor.set_user_query(query)
        if conversation is not None:
            self.tool_executor.set_conversation(conversation)
        loop_result = await self.agentic_loop.run(
            messages=messages,
            tools=tools,
            user=user
        )

        # 4. Merge trace from loop (renumber steps)
        for loop_step in loop_result.trace:
            loop_step["step"] = len(trace) + 1
            trace.append(loop_step)

        # 5. Add final response to trace
        trace.append({
            "step": len(trace) + 1,
            "type": "assistant_response",
            "content": loop_result.content,
        })

        # Calculate total execution time
        execution_time_ms = int((time.time() - start_time) * 1000)

        # 3f. GroundingGuard — check for monetary hallucination before returning
        final_content = loop_result.content
        grounding_result = _GROUNDING_GUARD.check(final_content, loop_result.provenance)
        if not grounding_result.passed and settings.GROUNDING_ENFORCEMENT == "reprompt":
            reprompt_messages = messages + [
                LLMMessage(role="assistant", content=final_content),
                LLMMessage(role="user", content=REPROMPT_INSTRUCTION),
            ]
            reprompt_result = await self.agentic_loop.run(
                messages=reprompt_messages,
                tools=tools,
                user=user,
            )
            reprompt_grounding = _GROUNDING_GUARD.check(
                reprompt_result.content, reprompt_result.provenance
            )
            if reprompt_grounding.passed:
                final_content = reprompt_result.content
            else:
                logger.error(
                    "[GroundingGuard] Reprompt still FAIL — returning fallback. "
                    "values=%s",
                    reprompt_grounding.monetary_values,
                )
                final_content = FALLBACK_MESSAGE

        # Log loop metadata
        logger.info(
            f"[Orchestrator] Query completed: "
            f"rounds={loop_result.rounds_executed}, "
            f"tools={len(loop_result.tool_calls_made)}, "
            f"terminated={loop_result.terminated_reason}, "
            f"failed={loop_result.is_failed}, "
            f"time={execution_time_ms}ms"
        )

        return create_verified_response(
            content=final_content,
            provenance=loop_result.provenance,
            tool_calls=loop_result.tool_calls_made,
            execution_time_ms=execution_time_ms,
            trace=trace,
            is_failed=loop_result.is_failed,
            input_tokens=loop_result.total_input_tokens,
            output_tokens=loop_result.total_output_tokens,
            total_cost_usd=loop_result.total_cost_usd,
            llm_calls_count=loop_result.llm_calls_count,
            rounds_executed=loop_result.rounds_executed,
            terminated_reason=loop_result.terminated_reason,
            model=getattr(self.llm, "model", None),
            llm_provider=getattr(self.llm, "provider_name", None),
            provider_metadata=loop_result.provider_metadata,
        )

    def _load_conversation(self, conversation_id: int):
        """Carrega Conversation do DB. Retorna None se não encontrada."""
        from app.models.conversation import Conversation
        return self.db.query(Conversation).filter(Conversation.id == conversation_id).first()

    async def _handle_hitl_pre_check(
        self,
        user: User,
        query: str,
        conversation,
        conversation_history,
        knowledge_context,
        timezone,
        start_time: float,
    ) -> Optional[VerifiedResponse]:
        """Verifica pending action antes do loop. Retorna VerifiedResponse ou None.

        - kind="expired": short-circuit com mensagem de expiração
        - kind="execute": executa a tool pendente, re-entra no loop para síntese
        - kind="discard": None — continua fluxo normal
        - None: None — sem pending, continua fluxo normal
        """
        from app.orchestrator.confirmation_service import ConfirmationService

        svc = ConfirmationService(self.db)
        resolution = svc.consume_pending(conversation, query)

        if resolution is None:
            return None

        if resolution.kind == "discard":
            return None

        execution_time_ms = int((time.time() - start_time) * 1000)

        if resolution.kind == "expired":
            return create_verified_response(
                content=resolution.message,
                provenance=DataProvenance(),
                tool_calls=[],
                execution_time_ms=execution_time_ms,
                trace=[{"step": 1, "type": "hitl_expired", "content": resolution.message}],
                is_failed=False,
                terminated_reason="hitl_expired",
            )

        # kind == "execute"
        pending = resolution.pending
        logger.info(f"[Orchestrator] HITL: executing pending tool {pending.tool_name}")

        # Executa a tool pendente com skip_guard=True (já confirmado)
        class _FakeToolCall:
            def __init__(self, name, arguments, id="hitl-pending"):
                self.name = name
                self.arguments = arguments
                self.id = id

        fake_tc = _FakeToolCall(
            name=pending.tool_name,
            arguments=pending.tool_args,
        )
        self.tool_executor.set_user_query(query)
        self.tool_executor.set_conversation(None)  # skip HITL pre-scan para esta execução
        exec_result = await self.tool_executor._execute_single(
            user=user,
            tool_call=fake_tc,
            skip_guard=True,
        )
        tool_result, tool_provenance = exec_result

        # Limpa pending APÓS execução retornar (sucesso ou falha)
        svc.clear(conversation)

        # Reconstrói messages com o resultado da tool para LLM sintetizar
        messages = self._build_messages(
            query, user, conversation_history,
            knowledge_context=knowledge_context,
            timezone=timezone,
        )
        tool_round_msgs = self._append_confirmed_tool_round(
            messages=messages,
            tool_call=fake_tc,
            tool_result=tool_result,
        )

        # Popula provenance
        provenance = DataProvenance()
        if tool_provenance:
            for source in tool_provenance.sources:
                provenance.sources.append(source)

        # Re-entra no loop para síntese (LLM vê o resultado no histórico)
        tools = self._get_available_tools(user)
        self.tool_executor.set_conversation(conversation)
        loop_result = await self.agentic_loop.run(
            messages=tool_round_msgs,
            tools=tools,
            user=user,
        )

        # Merge provenance do loop
        for source in loop_result.provenance.sources:
            provenance.sources.append(source)

        execution_time_ms = int((time.time() - start_time) * 1000)
        trace: List[Dict[str, Any]] = [
            {"step": 1, "type": "hitl_execute", "tool_name": pending.tool_name},
            *[dict(s, step=i + 2) for i, s in enumerate(loop_result.trace)],
        ]

        return create_verified_response(
            content=loop_result.content,
            provenance=provenance,
            tool_calls=[pending.tool_name] + loop_result.tool_calls_made,
            execution_time_ms=execution_time_ms,
            trace=trace,
            is_failed=loop_result.is_failed,
            input_tokens=loop_result.total_input_tokens,
            output_tokens=loop_result.total_output_tokens,
            total_cost_usd=loop_result.total_cost_usd,
            llm_calls_count=loop_result.llm_calls_count,
            rounds_executed=loop_result.rounds_executed,
            terminated_reason=loop_result.terminated_reason,
            model=getattr(self.llm, "model", None),
            llm_provider=getattr(self.llm, "provider_name", None),
            provider_metadata=loop_result.provider_metadata,
        )

    def _append_confirmed_tool_round(
        self,
        messages: List,
        tool_call,
        tool_result,
    ) -> List:
        """Injeta o par (assistant tool_call, tool result) no histórico para re-síntese."""
        # Cria uma LLMResponse sintética para aproveitar _append_tool_results()
        class _FakeResponse:
            content = None
            tool_calls = [tool_call]
            usage = None
            model = None

        result_dict = tool_result.to_dict()
        # Reutiliza _append_tool_results() do AgenticLoop para formatar corretamente
        return self.agentic_loop._append_tool_results(
            messages=messages,
            response=_FakeResponse(),
            results=[result_dict],
        )

    def _trim_history(self, history: List[Dict[str, str]]) -> List[Dict[str, str]]:
        """Retorna o subconjunto mais recente que cabe no token budget.

        Itera do mais recente ao mais antigo e para quando o budget é esgotado.
        A mensagem mais recente é sempre incluída, mesmo que exceda o budget sozinha.

        Budget reduzido a 95% para compensar o overhead do formato de transcrição:
        prefixos "Usuário (há Xh): " + tags <conversation_history> adicionam ~3%
        de chars em 20 mensagens. A margem de 5% absorve esse overhead sem
        ajustes dinâmicos.
        """
        budget = int(settings.HISTORY_MAX_TOKENS * 4 * 0.95)  # ~4 chars/token, 5% margem
        result = []
        for msg in reversed(history):
            if budget <= 0:
                break
            budget -= len(msg.get("content", ""))
            result.append(msg)
        return list(reversed(result))

    def _build_messages(
        self,
        query: str,
        user: User,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        *,
        knowledge_context: Optional[str] = None,
        timezone: Optional[str] = None,
    ) -> List[LLMMessage]:
        """Build message list for LLM.

        Deduplication: channel handlers save the inbound message to DB before
        calling the orchestrator, so the history snapshot may already contain
        the current query as its last entry.  We remove that entry here —
        the orchestrator is the single source of truth for message assembly
        and channels do not need to handle this themselves.

        History format: injected as a single user message containing a transcript
        with relative timestamps — eliminates LLM "ownership" bias over historical
        responses (the model no longer treats past assistant messages as its own
        recent output). See docs/architecture/memory_design.md §2.6.
        """
        messages = [
            LLMMessage(
                role="system",
                content=self._get_system_prompt(
                    user,
                    knowledge_context=knowledge_context,
                    timezone=timezone,
                )
            )
        ]

        # Add conversation history if provided, deduplicating the current query
        # if it was already persisted and appears as the last history entry.
        if conversation_history:
            history = conversation_history
            if (
                history
                and history[-1].get("role") == "user"
                and history[-1].get("content") == query
            ):
                history = history[:-1]
            trimmed = self._trim_history(history)
            if trimmed:
                from app.services.history import format_history_transcript
                transcript = format_history_transcript(trimmed)
                if transcript:
                    messages.append(LLMMessage(role="user", content=transcript))

        # Add current query
        messages.append(LLMMessage(
            role="user",
            content=query
        ))

        return messages

    def _get_system_prompt(
        self,
        user: User,
        *,
        knowledge_context: Optional[str] = None,
        timezone: Optional[str] = None,
    ) -> str:
        """Get system prompt for LLM via prompt builder."""
        from app.prompts.builder import build_system_prompt
        from app.channels.integration_flow_service import get_allowed_providers
        return build_system_prompt(
            registry=self.registry,
            active_providers=self._get_active_providers(user),
            knowledge_context=knowledge_context,
            timezone=timezone,
            allowed_providers=get_allowed_providers(user),
        )

    def _get_active_providers(self, user: User) -> List[str]:
        """Extract provider names from user's active credentials."""
        credentials = self.db.query(APICredential).filter(
            APICredential.user_id == user.id,
            APICredential.is_active == True
        ).all()
        return [
            (c.provider.value if hasattr(c.provider, "value") else c.provider).lower()
            for c in credentials
        ]

    def _get_available_tools(self, user: User) -> List[Dict[str, Any]]:
        """
        Get tools available for this user based on their active credentials,
        plus internal tools (always available).

        Returns neutral JSON Schema format. Each LLMProvider converts to its
        own wire format via format_tools() before calling the API.
        """
        tools = []

        # Agent tools (credential-gated)
        for provider in self._get_active_providers(user):
            agent = self.registry.get_agent(provider)
            if agent:
                tools.extend(agent.to_tools())

        # Internal tools (always available)
        tools.append({
            "name": "start_integration_setup",
            "description": (
                "Inicia o processo de configuração de uma integração. "
                "Com provider: gera link seguro + instruções de setup. "
                "Sem provider: lista integrações disponíveis para configurar. "
                "OBRIGATÓRIO: nunca gere links de configuração manualmente. "
                "Use SEMPRE esta ferramenta e repasse a resposta recebida INTEGRALMENTE ao usuário."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "provider": {
                        "type": "string",
                        "description": (
                            "Nome do provider a configurar (ex: 'asaas', "
                            "'google_calendar', 'mercadopago'). "
                            "Se omitido, lista todas as opções disponíveis."
                        ),
                    },
                },
                "required": [],
            },
        })

        return tools
