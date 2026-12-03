"""
Chat Streaming Endpoint - SSE para feedback em tempo real

Este endpoint envia eventos durante a execução:
- Para usuários: feedback superficial (loading com status)
- Para admins: debug completo (todas as queries e dados)
"""

import json
from datetime import datetime, timezone, timedelta
from typing import AsyncGenerator

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.deps import get_db, get_current_active_user
from app.db.session import SessionLocal
from app.core.config import settings
from app.core.rate_limiter import check_rate_limit
from app.models.user import User
from app.models.chat_message import ChatMessage, MessageRole
from app.schemas.chat import ChatMessageCreate
from app.llm.factory import LLMFactory, LLMWithFallback
from app.agents.registry import get_agent_registry
from app.orchestrator.query_orchestrator import QueryOrchestrator
from app.orchestrator.execution_tracker import ExecutionTracker
from app.services.history import fetch_chat_history
from app.services.subscription_service import SubscriptionService

router = APIRouter()


# LLM provider singleton — mesma lógica do chat.py
_llm_provider = None


def get_llm():
    global _llm_provider
    if _llm_provider is None:
        fallback_providers = LLMFactory.get_fallback_order(settings)
        if len(fallback_providers) > 1:
            _llm_provider = LLMWithFallback(settings)
        else:
            _llm_provider = LLMFactory.create_from_config(settings)
    return _llm_provider


async def generate_sse_events(
    user_id: int,
    query: str,
    conversation_history: list,
    is_admin: bool = False
) -> AsyncGenerator[str, None]:
    """
    Gera eventos SSE durante a execução da query.

    Delega inteiramente ao QueryOrchestrator (process_query_verified) para
    garantir paridade com o endpoint /chat: multi-turn, ActionGuard, OAuth
    refresh e session context corretos.

    Formato SSE:
        event: status
        data: {"stage": "analyzing", "message": "Analisando..."}

        event: complete
        data: {"content": "Resposta final", "verification": {...}}
    """
    tracker = ExecutionTracker(is_admin=is_admin)
    db = SessionLocal()

    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            yield f"event: error\ndata: {json.dumps({'error': 'User not found'})}\n\n"
            return

        orchestrator = QueryOrchestrator(get_llm(), get_agent_registry(), db)

        # Eventos iniciais de progresso
        tracker.emit_start(query)
        yield f"event: status\ndata: {json.dumps(tracker.steps[-1].to_user_dict() if not is_admin else tracker.steps[-1].to_admin_dict())}\n\n"

        tracker.emit_analyzing()
        yield f"event: status\ndata: {json.dumps(tracker.steps[-1].to_user_dict() if not is_admin else tracker.steps[-1].to_admin_dict())}\n\n"

        # Execução real — única fonte de verdade
        verified_response = await orchestrator.process_query_verified(
            user=user,
            query=query,
            conversation_history=conversation_history,
        )

        # Reconstrói eventos de tool call a partir do trace (batch, como antes)
        for step in verified_response.trace or []:
            if step.get("type") == "tool_call":
                tool_name = step.get("tool_name", "")
                parts = tool_name.split("_", 1)
                provider = parts[0] if parts else tool_name
                action = parts[1] if len(parts) > 1 else ""
                result = step.get("result", {})

                tracker.emit_api_call(
                    provider=provider,
                    action=action,
                    params=step.get("arguments") if is_admin else None,
                )
                yield f"event: status\ndata: {json.dumps(tracker.steps[-1].to_user_dict() if not is_admin else tracker.steps[-1].to_admin_dict())}\n\n"

                tracker.emit_api_result(
                    provider=provider,
                    action=action,
                    success=result.get("success", False),
                    result=result.get("data") if is_admin else None,
                    error=result.get("error"),
                )
                yield f"event: status\ndata: {json.dumps(tracker.steps[-1].to_user_dict() if not is_admin else tracker.steps[-1].to_admin_dict())}\n\n"

        tracker.emit_formatting()
        yield f"event: status\ndata: {json.dumps(tracker.steps[-1].to_user_dict() if not is_admin else tracker.steps[-1].to_admin_dict())}\n\n"

        tracker.emit_complete(verified_response.content[:100] if verified_response.content else None)

        # Salva mensagem do assistente
        if verified_response.content:
            assistant_message = ChatMessage(
                user_id=user.id,
                role=MessageRole.ASSISTANT,
                content=verified_response.content
            )
            db.add(assistant_message)
            db.commit()

        final_data = {
            "content": verified_response.content,
            "verification": {
                "is_verified": verified_response.is_verified,
                "confidence_score": verified_response.confidence_score,
                "warnings": verified_response.warnings,
                "providers_used": verified_response.providers_used,
            },
            "provenance": verified_response.provenance.get_ui_summary(),
            "metadata": {
                "tool_calls": verified_response.tool_calls_made,
                "execution_time_ms": verified_response.execution_time_ms,
            },
        }

        if is_admin:
            final_data["debug"] = {
                "execution_log": tracker.get_debug_log(),
                "summary": tracker.get_summary(),
            }

        yield f"event: complete\ndata: {json.dumps(final_data, ensure_ascii=False)}\n\n"

    except Exception as e:
        import traceback
        error_msg = str(e)
        error_traceback = traceback.format_exc()
        print(f"[STREAM ERROR] {error_msg}")
        print(f"[STREAM TRACEBACK] {error_traceback}")
        tracker.emit_error(error_msg)
        error_data = {"error": error_msg, "stage": "error"}
        if is_admin:
            error_data["debug"] = tracker.get_debug_log()
            error_data["traceback"] = error_traceback
        yield f"event: error\ndata: {json.dumps(error_data)}\n\n"
    finally:
        db.close()


@router.post("/stream")
async def stream_chat(
    message_data: ChatMessageCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """
    Stream chat response with real-time status updates via SSE.

    Events emitted:
    - **status**: Progress updates (stage, message)
    - **complete**: Final response with verification data
    - **error**: Error information

    For admin users, includes full debug information.
    """
    allowed, rate_info = await check_rate_limit(current_user.id, "chat")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=rate_info
        )

    subscription_service = SubscriptionService(db)
    can_query, limit_message = subscription_service.check_query_limit(current_user.id)
    if not can_query:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"message": limit_message, "code": "PLAN_LIMIT_REACHED"}
        )

    # Salva mensagem do usuário
    user_message = ChatMessage(
        user_id=current_user.id,
        role=MessageRole.USER,
        content=message_data.content
    )
    db.add(user_message)
    db.commit()

    # Histórico de conversa
    conversation_history = fetch_chat_history(db, current_user.id, exclude_last=True)

    is_admin = current_user.is_superuser if hasattr(current_user, 'is_superuser') else False

    return StreamingResponse(
        generate_sse_events(
            user_id=current_user.id,
            query=message_data.content,
            conversation_history=conversation_history,
            is_admin=is_admin
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )
