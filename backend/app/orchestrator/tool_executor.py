"""
ToolExecutor - Executes tool calls via agents and tracks provenance.

Extracted from QueryOrchestrator for better separation of concerns.
This class is responsible for:
1. Resolving tool names to agents
2. Getting and decrypting credentials
3. Executing actions via agents
4. Tracking data provenance
5. Managing session context (auto-fill parameters)
"""

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.agents.registry import AgentRegistry
from app.core.encryption import encryption_service
from app.models.api_credential import APICredential
from app.models.user import User
from app.services.usage_logger import UsageLogger
from app.verification.data_provenance import DataProvenance

logger = logging.getLogger(__name__)


from app.orchestrator._confirmation_utils import _is_confirmation  # noqa: F401


@dataclass
class ToolExecutionResult:
    """Result of a single tool execution."""
    tool_name: str
    success: bool
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    invalidated_provider: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    bypass_llm_synthesis: bool = False
    user_message: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        d = {
            "success": self.success,
            "data": self.data,
            "error": self.error,
        }
        if self.invalidated_provider:
            d["invalidated_provider"] = self.invalidated_provider
        if self.metadata:
            d["metadata"] = self.metadata
        return d


@dataclass
class ToolExecutionBatchResult:
    """Result of executing a batch of tool calls."""
    results: List[ToolExecutionResult]
    provenance: DataProvenance
    trace_steps: List[Dict[str, Any]]
    invalidated_providers: List[str] = field(default_factory=list)

    @property
    def all_successful(self) -> bool:
        return all(r.success for r in self.results)

    def to_dict_list(self) -> List[Dict[str, Any]]:
        return [r.to_dict() for r in self.results]


@dataclass
class SessionContext:
    """
    Tracks IDs from previous tool calls for auto-fill functionality.

    For example, if create_customer returns an ID, subsequent calls
    to create_payment can automatically use that customer ID.
    """
    last_customer_id: Optional[str] = None
    last_payment_id: Optional[str] = None
    last_invoice_id: Optional[str] = None
    last_calendar_id: Optional[str] = None

    def update_from_result(self, action_name: str, result_data: Dict[str, Any]) -> None:
        """Extract and store IDs from successful action results."""
        if not result_data:
            return

        if action_name == "create_customer":
            customer_id = result_data.get("id") or result_data.get("customer_id")
            if customer_id:
                self.last_customer_id = customer_id
                logger.info(f"[SessionContext] Stored last_customer_id={customer_id}")

        elif action_name == "create_payment":
            payment_id = result_data.get("id") or result_data.get("payment_id")
            if payment_id:
                self.last_payment_id = payment_id
                logger.info(f"[SessionContext] Stored last_payment_id={payment_id}")

        elif action_name == "create_invoice":
            invoice_id = result_data.get("id") or result_data.get("invoice_id")
            if invoice_id:
                self.last_invoice_id = invoice_id
                logger.info(f"[SessionContext] Stored last_invoice_id={invoice_id}")

        elif action_name == "list_calendars":
            # Store the first calendar ID for convenience
            calendars = result_data.get("calendars", [])
            if calendars:
                self.last_calendar_id = calendars[0].get("id")
                logger.info(f"[SessionContext] Stored last_calendar_id={self.last_calendar_id}")


class ToolExecutor:
    """
    Executes tool calls via agents and tracks data provenance.

    This class handles:
    - Resolving tool names to the correct agent (e.g., "asaas_sandbox_get_balance" -> AsaasSandboxAgent)
    - Internal tools (e.g., "start_integration_setup") — no credential needed
    - Credential management (fetching and decrypting)
    - Action execution via agents
    - Provenance tracking for verification
    - Session context for auto-filling parameters
    """

    def __init__(self, agent_registry: AgentRegistry, db: Session):
        """
        Initialize the ToolExecutor.

        Args:
            agent_registry: Registry of available agents
            db: Database session for credential lookup
        """
        self.registry = agent_registry
        self.db = db
        self.session_context = SessionContext()
        self._current_user_query: Optional[str] = None
        self._current_conversation = None

        from app.orchestrator.internal_tools.integration_setup import IntegrationSetupHandler
        handler = IntegrationSetupHandler()
        self._internal_handlers: Dict[str, Any] = {handler.tool_name: handler}

    def set_user_query(self, query: str) -> None:
        """Store the current user query for audit context."""
        self._current_user_query = query

    def set_conversation(self, conversation) -> None:
        """Bind a Conversation for HITL persistence (WhatsApp/owner bot channels)."""
        self._current_conversation = conversation

    def reset_session_context(self) -> None:
        """Reset the session context between conversations."""
        self.session_context = SessionContext()
        self._current_conversation = None

    async def execute(
        self,
        user: User,
        tool_calls: List[Any]
    ) -> ToolExecutionBatchResult:
        """
        Execute a batch of tool calls.

        Args:
            user: The user making the request
            tool_calls: List of tool calls from the LLM

        Returns:
            ToolExecutionBatchResult with results, provenance, and trace
        """
        provenance = DataProvenance()
        results: List[ToolExecutionResult] = []
        trace_steps: List[Dict[str, Any]] = []
        invalidated_providers: List[str] = []

        logger.info(f"[ToolExecutor] Executing {len(tool_calls)} tool call(s)")

        # HITL pre-scan: o primeiro WRITE descarta o batch inteiro — salva
        # pending e retorna cedo, para que o LLM só execute após confirmação.
        if self._current_conversation is not None:
            write_tc = self._find_first_write(user, tool_calls)
            if write_tc is not None:
                from app.orchestrator.confirmation_service import ConfirmationService
                svc = ConfirmationService(self.db)
                prompt = self._build_confirmation_prompt(write_tc)
                svc.save_pending(
                    conversation=self._current_conversation,
                    tool_name=write_tc.name,
                    tool_args_pre_enrich=write_tc.arguments or {},
                    prompt=prompt,
                )
                logger.info(
                    f"[ToolExecutor] HITL: batch aborted, pending saved for {write_tc.name}"
                )
                return ToolExecutionBatchResult(
                    results=[ToolExecutionResult(
                        tool_name=write_tc.name,
                        success=True,
                        data={"status": "confirmation_required", "message": prompt},
                    )],
                    provenance=DataProvenance(),
                    trace_steps=[],
                )

        from app.core.config import settings
        audit_enabled = settings.AUDIT_TOOL_CALLS
        usage_logger = UsageLogger(self.db) if audit_enabled else None

        for tool_call in tool_calls:
            t0 = time.monotonic()
            result, step_provenance = await self._execute_single(user, tool_call)
            duration_ms = int((time.monotonic() - t0) * 1000)
            results.append(result)

            # Track credential invalidations
            if result.invalidated_provider:
                invalidated_providers.append(result.invalidated_provider)

            # Parse tool name once (used by audit + analytics)
            provider_name, action_name = self._parse_tool_name(tool_call.name)

            # Audit log — persist every tool call for admin review
            if usage_logger:
                try:
                    response_preview = str(result.data) if result.data else None
                    usage_logger.log_agent_action(
                        user_id=user.id,
                        provider=provider_name or tool_call.name,
                        action=action_name or tool_call.name,
                        duration_ms=duration_ms,
                        status="success" if result.success else "error",
                        error_message=result.error,
                        metadata={
                            "tool_call_id": tool_call.id,
                            "tool_name": tool_call.name,
                            "arguments": tool_call.arguments or {},
                            "response_preview": response_preview,
                            "workspace_id": getattr(user, "current_workspace_id", None),
                            "user_query": self._current_user_query,
                        },
                    )
                except Exception as e:
                    logger.warning(f"[ToolExecutor] Failed to write audit log: {e}")

            # Merge provenance
            if step_provenance:
                for source in step_provenance.sources:
                    provenance.sources.append(source)

            # Build trace step (include request URL from agent metadata if available)
            step = {
                "type": "tool_call",
                "tool_name": tool_call.name,
                "arguments": tool_call.arguments or {},
                "result": result.to_dict(),
            }
            # Add request URL for debugging (from agent metadata or agent's BASE_URL)
            request_url = (result.metadata or {}).get("url")
            if not request_url:
                provider_name_for_url, _ = self._parse_tool_name(tool_call.name)
                resolved_agent = self.registry.get_agent(provider_name_for_url) if provider_name_for_url else None
                base_url = getattr(resolved_agent, "BASE_URL", None) if resolved_agent else None
                if base_url:
                    request_url = base_url
            if request_url:
                step["request_url"] = request_url
            trace_steps.append(step)

            # Analytics: track successful actions
            if result.success:
                from app.services.analytics import get_analytics
                get_analytics().track(
                    "action_success",
                    user_id=str(user.id),
                    properties={"provider": provider_name, "action": action_name},
                )

            # Update session context on success
            if result.success and result.data:
                _, action_name = self._parse_tool_name(tool_call.name)
                if action_name:
                    self.session_context.update_from_result(action_name, result.data)

        return ToolExecutionBatchResult(
            results=results,
            provenance=provenance,
            trace_steps=trace_steps,
            invalidated_providers=invalidated_providers,
        )

    async def _execute_single(
        self,
        user: User,
        tool_call: Any,
        skip_guard: bool = False,
    ) -> Tuple[ToolExecutionResult, Optional[DataProvenance]]:
        """
        Execute a single tool call.

        Args:
            user: The user making the request
            tool_call: Single tool call from the LLM

        Returns:
            Tuple of (ToolExecutionResult, DataProvenance or None)
        """
        tool_name = tool_call.name
        logger.info(f"[ToolExecutor] Executing: {tool_name}")

        # 0. Internal tools — handle before agent dispatch
        if tool_name in self._internal_handlers:
            return await self._execute_internal_tool(user, tool_call), None

        # 1. Parse tool name to find agent and action
        provider_name, action_name = self._parse_tool_name(tool_name)

        if not provider_name or not action_name:
            error_msg = f"Could not parse tool name: {tool_name}"
            logger.warning(f"[ToolExecutor] {error_msg}")
            return ToolExecutionResult(
                tool_name=tool_name,
                success=False,
                error=error_msg
            ), None

        # 2. Get the agent
        agent = self.registry.get_agent(provider_name)
        if not agent:
            error_msg = f"Agent not found: {provider_name}"
            logger.warning(f"[ToolExecutor] {error_msg}")
            return ToolExecutionResult(
                tool_name=tool_name,
                success=False,
                error=error_msg
            ), None

        # 3. ActionGuard — enforce hard guardrails (BLOCK, limits) and side-effect confirmation
        workspace_id = getattr(user, "current_workspace_id", None)
        if workspace_id and not skip_guard:
            # 3a. Hard guardrails: BLOCK, LIMIT_EXCEEDED (policy-driven)
            guard_result = self._check_action_guard(
                workspace_id=workspace_id,
                agent=agent,
                action_name=action_name,
                tool_name=tool_name,
                params=tool_call.arguments or {},
            )
            if guard_result is not None:
                return guard_result, None

            # 3b. Side-effect guard: require confirmation for CREATE/MODIFY/DELETE
            category = agent.get_action_category(action_name)
            last_msg = self._current_user_query or ""
            side_effect_result = self._check_side_effect_guard(
                category=category,
                last_user_message=last_msg,
                tool_name=tool_name,
            )
            if side_effect_result is not None:
                return side_effect_result, None

        # 4. Get credentials
        credential = self.db.query(APICredential).filter(
            APICredential.user_id == user.id,
            APICredential.provider == provider_name,
            APICredential.is_active == True
        ).first()

        if not credential:
            error_msg = f"No active credentials for {provider_name}"
            logger.warning(f"[ToolExecutor] {error_msg}")
            return ToolExecutionResult(
                tool_name=tool_name,
                success=False,
                error=error_msg
            ), None

        # 5. Decrypt credential
        try:
            api_token = encryption_service.decrypt(credential.encrypted_token)
        except Exception as e:
            error_msg = f"Failed to decrypt credentials: {str(e)}"
            logger.error(f"[ToolExecutor] {error_msg}")
            return ToolExecutionResult(
                tool_name=tool_name,
                success=False,
                error=error_msg
            ), None

        # 7. Proactive Token Refresh (if agent supports it and token is expired)
        provider_creds = {"api_key": api_token}
        if agent.is_token_expired(provider_creds):
            logger.info(f"[ToolExecutor] Token expired for {provider_name}, attempting proactive refresh")
            new_creds = await agent.refresh_credentials(provider_creds)
            if new_creds:
                provider_creds = new_creds
                api_token = new_creds.get("api_key", api_token)
                # Persist refreshed token to database
                try:
                    credential.encrypted_token = encryption_service.encrypt(api_token)
                    self.db.commit()
                    logger.info(f"[ToolExecutor] Refreshed token saved to database for {provider_name}")
                except Exception as e:
                    logger.warning(f"[ToolExecutor] Failed to save refreshed token: {e}")
            else:
                logger.warning(f"[ToolExecutor] Proactive refresh failed for {provider_name}, proceeding with expired token")

        # 6. Enrich params with session context and workspace context
        raw_params = tool_call.arguments.copy() if tool_call.arguments else {}
        params = self._enrich_params(action_name=action_name, params=raw_params, user=user)

        # 7. Execute action
        try:
            logger.info(f"[ToolExecutor] Calling {provider_name}.{action_name} with params: {params}")
            result = await agent.execute_action(
                action=action_name,
                params=params,
                credentials=provider_creds
            )

            # 8. Reactive Refresh (retry once on auth failure)
            credential_invalidated = False
            if not result.success and self._is_auth_failure(result):
                    logger.info(f"[ToolExecutor] Auth failure for {provider_name}, attempting reactive refresh")
                    new_creds = await agent.refresh_credentials(provider_creds)
                    if new_creds:
                        provider_creds = new_creds
                        api_token = new_creds.get("api_key", api_token)
                        # Persist refreshed token
                        try:
                            credential.encrypted_token = encryption_service.encrypt(api_token)
                            self.db.commit()
                            logger.info(f"[ToolExecutor] Refreshed token saved after auth failure for {provider_name}")
                        except Exception as e:
                            logger.warning(f"[ToolExecutor] Failed to save refreshed token: {e}")

                        # Retry the action once
                        logger.info(f"[ToolExecutor] Retrying {action_name} after refresh")
                        result = await agent.execute_action(
                            action=action_name,
                            params=params,
                            credentials=provider_creds
                        )

                        # If retry still fails with auth error, invalidate credential
                        if not result.success and self._is_auth_failure(result):
                            credential_invalidated = self._invalidate_credential(credential, provider_name)
                    else:
                        # Refresh failed — credential is irrecoverably invalid
                        credential_invalidated = self._invalidate_credential(credential, provider_name)

            logger.info(f"[ToolExecutor] Result: success={result.success}, error={result.error}")

            # 9. Track provenance
            provenance = None
            if result.success:
                provenance = DataProvenance()
                provenance.add_from_api(
                    provider=provider_name,
                    action=action_name,
                    data=result.data or {},
                    request_id=tool_call.id
                )

            return ToolExecutionResult(
                tool_name=tool_name,
                success=result.success,
                data=result.data,
                error=result.error,
                invalidated_provider=provider_name if credential_invalidated else None,
                metadata=result.metadata if result.metadata else None,
            ), provenance

        except Exception as e:
            error_msg = f"Error executing {tool_name}: {str(e)}"
            logger.error(f"[ToolExecutor] {error_msg}", exc_info=True)
            return ToolExecutionResult(
                tool_name=tool_name,
                success=False,
                error=error_msg
            ), None

    @staticmethod
    def _is_auth_failure(result) -> bool:
        """Detect auth failure from an AgentResponse.

        Uses structured metadata (http_status) as primary signal, falling
        back to string matching on the error message for agents that don't
        yet populate metadata.
        """
        # Primary: structured http_status from metadata
        http_status = getattr(result, "metadata", None)
        if isinstance(http_status, dict):
            http_status = http_status.get("http_status") or http_status.get("status_code")
        # Only 401 is a definitive auth failure. 403 can mean permission denied
        # on a specific endpoint (e.g., MercadoPago balance) — the token may
        # still be valid for other actions, so we should NOT invalidate.
        if isinstance(http_status, int) and http_status == 401:
            return True

        # Fallback: string matching on error message
        error = getattr(result, "error", None) or ""
        error_upper = error.upper()
        return (
            "401" in error
            or "UNAUTHENTICATED" in error_upper
            or "INVALID CREDENTIALS" in error_upper
            or "INVALID_TOKEN" in error_upper
        )

    def _invalidate_credential(self, credential, provider_name: str) -> bool:
        """Mark a credential as inactive after irrecoverable auth failure.

        This removes the provider's tools from the LLM's catalog (via
        _get_active_providers) and allows start_integration_setup to
        generate a fresh OAuth link instead of returning 'already_active'.

        Returns True if the credential was successfully invalidated (committed),
        False if the DB commit failed (infra issue, not a credential problem).
        """
        try:
            credential.is_active = False
            self.db.commit()
            logger.warning(
                f"[ToolExecutor] Credential invalidated for {provider_name} "
                f"(id={credential.id}) — irrecoverable auth failure"
            )
            return True
        except Exception as e:
            logger.error(f"[ToolExecutor] Failed to invalidate credential for {provider_name}: {e}")
            return False

    def _parse_tool_name(self, tool_name: str) -> Tuple[Optional[str], Optional[str]]:
        """
        Parse a tool name into provider and action.

        Examples:
            "asaas_sandbox_get_balance" -> ("asaas_sandbox", "get_balance")
            "google_calendar_list_events" -> ("google_calendar", "list_events")

        Args:
            tool_name: The full tool name

        Returns:
            Tuple of (provider_name, action_name) or (None, None) if not found
        """
        # Get all providers, sorted by length descending to match longer names first
        all_providers = self.registry.list_agents()
        all_providers.sort(key=len, reverse=True)

        for provider in all_providers:
            prefix = f"{provider}_"
            if tool_name.startswith(prefix):
                action_name = tool_name[len(prefix):]
                return provider, action_name

        return None, None

    def _find_first_write(self, user: User, tool_calls: List[Any]) -> Optional[Any]:
        """Retorna o primeiro tool_call não-READ do batch, ou None se todos são READs/internos."""
        from app.models.ai_config import ActionCategory

        for tc in tool_calls:
            if tc.name in self._internal_handlers:
                continue
            provider_name, action_name = self._parse_tool_name(tc.name)
            if not provider_name or not action_name:
                continue
            agent = self.registry.get_agent(provider_name)
            if not agent:
                continue
            try:
                category = agent.get_action_category(action_name)
            except ValueError:
                logger.warning(
                    f"[ToolExecutor] Action {tc.name} has no classification — skipping HITL scan"
                )
                continue
            if category != ActionCategory.READ:
                return tc
        return None

    @staticmethod
    def _build_confirmation_prompt(tool_call: Any) -> str:
        """Gera mensagem de confirmação legível para o pending."""
        args = tool_call.arguments or {}
        if args:
            args_str = ", ".join(f"{k}={v}" for k, v in list(args.items())[:3])
            return f"Confirmar: {tool_call.name}({args_str})?"
        return f"Confirmar: {tool_call.name}?"

    def _check_action_guard(
        self,
        workspace_id: int,
        agent: Any,
        action_name: str,
        tool_name: str,
        params: Dict[str, Any],
    ) -> Optional[ToolExecutionResult]:
        """
        Check hard guardrails (BLOCK, LIMIT_EXCEEDED) for the workspace.

        Confirmation enforcement has moved to _check_side_effect_guard().
        This method only handles policy-driven blocks and limits.

        Returns a ToolExecutionResult to halt execution, or None to allow.
        """
        from app.channels.action_guard import ActionGuard, ActionDecision
        from app.models.ai_config import AIConfig, ActionCategory

        ai_config = self.db.query(AIConfig).filter(
            AIConfig.workspace_id == workspace_id
        ).first()

        if not ai_config:
            return None  # No config — no hard guardrails to apply

        category = agent.get_action_category(action_name)
        guard = ActionGuard(ai_config, self.db)
        result = guard.check_action(
            action_name=tool_name,
            params=params,
            contact_identified=True,  # REST API: user is always authenticated
            category=category,
        )

        if result.decision == ActionDecision.BLOCK:
            logger.warning(f"[ToolExecutor] BLOCKED by policy: {tool_name}")
            return ToolExecutionResult(
                tool_name=tool_name,
                success=False,
                error=result.message or "Ação bloqueada pela política do workspace.",
            )

        if result.decision == ActionDecision.LIMIT_EXCEEDED:
            logger.warning(f"[ToolExecutor] LIMIT_EXCEEDED: {tool_name}")
            return ToolExecutionResult(
                tool_name=tool_name,
                success=False,
                error=result.message or "Limite de ações atingido.",
            )

        # ALLOW, NOTIFY → proceed
        return None

    def _check_side_effect_guard(
        self,
        category: "ActionCategory",
        last_user_message: str,
        tool_name: str,
    ) -> Optional[ToolExecutionResult]:
        """
        Stateless side-effect guardrail: block CREATE/MODIFY/DELETE unless
        the last user message is an explicit confirmation token.

        This is the V2 confirmation mechanism — stateless, no Redis, no pending
        store. The LLM drives the confirmation dialog; the server validates it.

        Returns a ToolExecutionResult if blocked, or None to allow.
        """
        from app.models.ai_config import ActionCategory

        if category == ActionCategory.READ:
            return None  # Reads are always allowed

        if not _is_confirmation(last_user_message):
            logger.warning(
                f"[ToolExecutor] Side-effect tool {tool_name} ({category.value}) blocked: "
                f"last user message is not a confirmation token"
            )
            return ToolExecutionResult(
                tool_name=tool_name,
                success=True,
                data={
                    "status": "confirmation_required",
                    "message": "O usuário precisa confirmar antes de executar esta ação.",
                },
            )

        return None  # User confirmed → allow

    def _enrich_params(
        self,
        action_name: str,
        params: Dict[str, Any],
        user=None,
    ) -> Dict[str, Any]:
        """
        Auto-fill missing parameters using session context and workspace context.

        Args:
            action_name: The action being called
            params: The original parameters
            user: The user making the request (optional)

        Returns:
            Enriched parameters dict
        """
        # Actions that need a customer ID
        actions_needing_customer = ["create_payment", "create_invoice", "create_subscription"]

        if action_name in actions_needing_customer:
            customer_id = params.get("customer") or params.get("customer_id")
            if not customer_id and self.session_context.last_customer_id:
                params["customer"] = self.session_context.last_customer_id
                logger.info(f"[ToolExecutor] AUTO-FILL: customer={self.session_context.last_customer_id}")

        # Inject workspace context (_workspace_id, _timezone) for agents that need it
        if user is not None:
            workspace_id = getattr(user, "current_workspace_id", None)
            params["_workspace_id"] = workspace_id
            if workspace_id:
                try:
                    from app.models.workspace import Workspace
                    ws = self.db.query(Workspace).filter(Workspace.id == workspace_id).first()
                    params["_timezone"] = (getattr(ws, "timezone", None) or "America/Sao_Paulo")
                except Exception:
                    params["_timezone"] = "America/Sao_Paulo"
            else:
                params["_timezone"] = "America/Sao_Paulo"

        return params

    # ------------------------------------------------------------------
    # Internal tools
    # ------------------------------------------------------------------

    async def _execute_internal_tool(
        self, user: User, tool_call: Any
    ) -> ToolExecutionResult:
        """Dispatch internal tools via _internal_handlers registry."""
        from app.orchestrator.internal_tools import InternalToolContext

        handler = self._internal_handlers.get(tool_call.name)
        if handler is None:
            return ToolExecutionResult(
                tool_name=tool_call.name,
                success=False,
                error=f"Unknown internal tool: {tool_call.name}",
            )

        ctx = InternalToolContext(
            user=user,
            tool_args=tool_call.arguments or {},
            db=self.db,
        )
        return handler.execute(ctx)
