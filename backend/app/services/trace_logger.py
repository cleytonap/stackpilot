"""
Trace Logger Service — persists full interaction traces for admin audit.

Captures: user query → tool calls (with API responses) → LLM response.
Also logs LLM usage to UsageLog (currently absent from the system).
"""

import logging
from typing import Optional, Dict, Any

from sqlalchemy.orm import Session

from app.models.query_trace import QueryTrace
from app.orchestrator.verified_response import VerifiedResponse
from app.db.session import SessionLocal

logger = logging.getLogger(__name__)


class TraceLogger:
    """Persists a QueryTrace row for each user query processed by the orchestrator."""

    def __init__(self, db: Session):
        self.db = db

    def save_trace(
        self,
        result: VerifiedResponse,
        *,
        user_id: Optional[int],
        query: str,
        contact_id: Optional[int] = None,
        channel_id: Optional[int] = None,
        conversation_id: Optional[int] = None,
        is_owner_channel: bool = False,
        inbound_message_id: Optional[int] = None,
        outbound_message_id: Optional[int] = None,
    ) -> Optional[QueryTrace]:
        """
        Persist a full interaction trace from a VerifiedResponse.

        Returns the QueryTrace row (already flushed, not yet committed).
        The caller is responsible for committing the transaction.
        """
        try:
            # Build provenance summary (lightweight serialization)
            provenance_summary = None
            try:
                provenance_summary = result.provenance.get_ui_summary()
            except Exception:
                pass

            trace = QueryTrace(
                user_id=user_id,
                contact_id=contact_id,
                channel_id=channel_id,
                conversation_id=conversation_id,
                user_query=query,
                trace=result.trace,
                response_content=result.content,
                model=result.model,
                llm_provider=result.llm_provider,
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
                total_cost_usd=result.total_cost_usd,
                execution_time_ms=result.execution_time_ms,
                rounds_executed=result.rounds_executed,
                llm_calls_count=result.llm_calls_count,
                terminated_reason=result.terminated_reason,
                tool_calls_made=result.tool_calls_made,
                providers_used=result.providers_used,
                confidence_score=result.confidence_score,
                has_unverified_data=not result.is_verified,
                provenance_summary=provenance_summary,
                is_failed=result.is_failed,
                is_owner_channel=is_owner_channel,
                inbound_message_id=inbound_message_id,
                outbound_message_id=outbound_message_id,
                provider_metadata=result.provider_metadata or None,
            )

            self.db.add(trace)
            self.db.flush()

            # Also log LLM usage to UsageLog (currently missing from the system)
            self._log_llm_usage(trace)

            logger.info(
                f"[TraceLogger] Saved trace id={trace.id} "
                f"user={user_id} tools={result.tool_calls_made} "
                f"rounds={result.rounds_executed} cost=${result.total_cost_usd:.4f}"
            )
            return trace

        except Exception as e:
            logger.error(f"[TraceLogger] Failed to save trace: {e}", exc_info=True)
            return None

    def _log_llm_usage(self, trace: QueryTrace) -> None:
        """Log aggregate LLM usage to UsageLog for billing/analytics."""
        try:
            from app.services.usage_logger import UsageLogger

            usage_logger = UsageLogger(self.db)
            usage_logger.log_llm_prompt(
                user_id=trace.user_id or 0,
                model=trace.model or "unknown",
                input_tokens=trace.input_tokens,
                output_tokens=trace.output_tokens,
                cost_usd=trace.total_cost_usd,
                duration_ms=trace.execution_time_ms,
                provider=trace.llm_provider or "unknown",
                status="error" if trace.is_failed else "success",
                metadata={
                    "trace_id": trace.id,
                    "rounds": trace.rounds_executed,
                    "tools": trace.tool_calls_made,
                    "terminated_reason": trace.terminated_reason,
                },
            )
        except Exception as e:
            logger.warning(f"[TraceLogger] Failed to log LLM usage: {e}")

    @staticmethod
    def build_ai_metadata(result: VerifiedResponse, trace_id: Optional[int] = None) -> Dict[str, Any]:
        """Build ai_metadata dict for ConversationMessage."""
        return {
            "trace_id": trace_id,
            "model": result.model,
            "tokens_used": result.input_tokens + result.output_tokens,
            "input_tokens": result.input_tokens,
            "output_tokens": result.output_tokens,
            "cost_usd": result.total_cost_usd,
            "tools_called": result.tool_calls_made,
            "providers_used": result.providers_used,
            "confidence": result.confidence_score,
            "processing_time_ms": result.execution_time_ms,
            "rounds_executed": result.rounds_executed,
            "terminated_reason": result.terminated_reason,
        }

async def log_trace_background(
    result: VerifiedResponse,
    *,
    user_id: Optional[int],
    query: str,
    contact_id: Optional[int] = None,
    channel_id: Optional[int] = None,
    conversation_id: Optional[int] = None,
    is_owner_channel: bool = False,
    inbound_message_id: Optional[int] = None,
    outbound_message_id: Optional[int] = None,
) -> None:
    """
    Executa TraceLogger numa task de background COM SUA PRÓPRIA SESSÃO DB.
    Isso previne qualquer bloqueio síncrono no event loop principal durante o flush/commit,
    melhorando a performance da mensageria no webhook.
    """
    db = SessionLocal()
    try:
        logger_svc = TraceLogger(db)
        logger_svc.save_trace(
            result,
            user_id=user_id,
            query=query,
            contact_id=contact_id,
            channel_id=channel_id,
            conversation_id=conversation_id,
            is_owner_channel=is_owner_channel,
            inbound_message_id=inbound_message_id,
            outbound_message_id=outbound_message_id,
        )
        db.commit()
    except Exception as e:
        logger.error(f"[TraceLogger:Background] Failed to save trace: {e}")
        db.rollback()
    finally:
        db.close()
