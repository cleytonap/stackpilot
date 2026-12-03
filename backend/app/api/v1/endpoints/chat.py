"""API endpoints for chat interface"""
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List

from app.core.deps import get_db, get_current_active_user
from app.core.config import settings
from app.core.rate_limiter import check_rate_limit
from app.models.user import User
from app.models.chat_message import ChatMessage, MessageRole
from app.schemas.chat import (
    ChatMessageCreate,
    ChatMessageResponse,
    ChatResponse,
    ChatHistoryResponse,
    VerifiedChatResponse,
    VerificationMetadata,
    ProvenanceSummary,
    ResponseMetadata
)
from app.llm.factory import LLMFactory, LLMWithFallback
from app.agents.registry import get_agent_registry
from app.orchestrator.query_orchestrator import QueryOrchestrator
from app.services.history import fetch_chat_history
from app.services.subscription_service import SubscriptionService

router = APIRouter()


# LLM provider is expensive to create — keep as singleton.
# QueryOrchestrator is lightweight and holds a db session,
# so it must be created per-request to avoid stale session bugs.
_llm_provider = None


def _get_llm_provider():
    """Return the singleton LLM provider, initializing it on first call."""
    global _llm_provider
    if _llm_provider is None:
        try:
            fallback_providers = LLMFactory.get_fallback_order(settings)
            if len(fallback_providers) > 1:
                _llm_provider = LLMWithFallback(settings)
            else:
                _llm_provider = LLMFactory.create_from_config(settings)
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to initialize LLM provider: {str(e)}"
            )
    return _llm_provider


@router.post("/", response_model=ChatResponse, status_code=status.HTTP_201_CREATED)
async def send_message(
    message_data: ChatMessageCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """
    Send a message and receive assistant response.
    
    Phase 4: Integrated with LLM (Claude/OpenAI) + API Agents
    Phase 5: Rate limiting enabled
    
    Flow:
    1. Check rate limit
    2. Save user message
    3. Get conversation history
    4. Process query via orchestrator (LLM + Agents)
    5. Save assistant response
    6. Return both messages
    """
    # Check rate limit
    allowed, rate_info = await check_rate_limit(current_user.id, "chat")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "message": rate_info.get("message", "Rate limit exceeded"),
                "retry_after": rate_info.get("retry_after", 60)
            },
            headers={"Retry-After": str(rate_info.get("retry_after", 60))}
        )
    
    # Check subscription plan limits
    subscription_service = SubscriptionService(db)
    can_query, limit_message = subscription_service.check_query_limit(current_user.id)
    if not can_query:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "message": limit_message,
                "code": "PLAN_LIMIT_REACHED",
                "upgrade_url": "/pricing"
            }
        )
    
    # Save user message
    user_message = ChatMessage(
        user_id=current_user.id,
        role=MessageRole.USER,
        content=message_data.content
    )
    db.add(user_message)
    db.commit()
    db.refresh(user_message)
    
    # Build orchestrator using the same db session so that any ConnectTokens
    # flushed during tool execution are committed together with the response.
    orchestrator = QueryOrchestrator(
        llm_provider=_get_llm_provider(),
        agent_registry=get_agent_registry(),
        db=db,
    )

    # Get recent conversation history for context
    conversation_history = fetch_chat_history(db, current_user.id, exclude_last=True)
    
    # Process query via orchestrator
    try:
        assistant_content = await orchestrator.process_query(
            user=current_user,
            query=message_data.content,
            conversation_history=conversation_history
        )
    except Exception as e:
        # Log error and return friendly message
        print(f"Error processing query: {str(e)}")
        assistant_content = (
            "Desculpe, ocorreu um erro ao processar sua pergunta. "
            "Por favor, tente novamente ou reformule sua pergunta."
        )
    
    # Save assistant message
    assistant_message = ChatMessage(
        user_id=current_user.id,
        role=MessageRole.ASSISTANT,
        content=assistant_content
    )
    db.add(assistant_message)
    db.commit()
    db.refresh(assistant_message)
    
    # Increment usage counter
    subscription_service.increment_usage(current_user.id)
    
    # Check if approaching limit and add warning
    warning = subscription_service.get_warning_message(current_user.id)
    if warning:
        assistant_content = f"{assistant_content}\n\n---\n{warning}"
        assistant_message.content = assistant_content
        db.commit()
    
    return ChatResponse(
        user_message=ChatMessageResponse.model_validate(user_message),
        assistant_message=ChatMessageResponse.model_validate(assistant_message)
    )


@router.get("/history", response_model=ChatHistoryResponse)
def get_chat_history(
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Get chat history for the current user.
    
    History is limited based on subscription plan:
    - Free: 7 days
    - Pro: 30 days
    - Business: 90 days
    - Enterprise: 365 days
    """
    from datetime import datetime, timedelta
    
    # Get user's subscription to determine history limit
    subscription_service = SubscriptionService(db)
    subscription = subscription_service.get_user_subscription(current_user.id)
    
    # Get history_days limit from plan (default to 7 for free)
    history_days = 7
    if subscription:
        history_days = subscription.limits.get("history_days", 7)
    
    # Calculate cutoff date
    cutoff_date = datetime.utcnow() - timedelta(days=history_days)
    
    # Query messages within the allowed period
    messages = db.query(ChatMessage).filter(
        ChatMessage.user_id == current_user.id,
        ChatMessage.created_at >= cutoff_date
    ).order_by(ChatMessage.created_at.desc()).limit(limit).all()
    
    # Reverse to show oldest first
    messages.reverse()
    
    # Total within allowed period
    total = db.query(ChatMessage).filter(
        ChatMessage.user_id == current_user.id,
        ChatMessage.created_at >= cutoff_date
    ).count()
    
    return ChatHistoryResponse(
        messages=[ChatMessageResponse.model_validate(msg) for msg in messages],
        total=total
    )


@router.delete("/history", status_code=status.HTTP_204_NO_CONTENT)
def clear_chat_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Clear all chat history for the current user
    """
    db.query(ChatMessage).filter(
        ChatMessage.user_id == current_user.id
    ).delete()
    db.commit()
    
    return None


@router.post("/verified", response_model=VerifiedChatResponse, status_code=status.HTTP_201_CREATED)
async def send_message_verified(
    message_data: ChatMessageCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """
    Send a message and receive a VERIFIED assistant response.
    
    This endpoint is identical to POST / but returns additional metadata:
    - **verification**: Whether the response is grounded in real API data
    - **provenance**: Where each piece of data came from (badges for UI)
    - **metadata**: Tool calls made and execution time
    
    Use this endpoint when you need to show the user where data came from,
    which is critical for building trust in financial applications.
    """
    # Check rate limit
    allowed, rate_info = await check_rate_limit(current_user.id, "chat")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "message": rate_info.get("message", "Rate limit exceeded"),
                "retry_after": rate_info.get("retry_after", 60)
            },
            headers={"Retry-After": str(rate_info.get("retry_after", 60))}
        )
    
    # Check subscription plan limits
    subscription_service = SubscriptionService(db)
    can_query, limit_message = subscription_service.check_query_limit(current_user.id)
    if not can_query:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "message": limit_message,
                "code": "PLAN_LIMIT_REACHED",
                "upgrade_url": "/pricing"
            }
        )
    
    # Save user message
    user_message = ChatMessage(
        user_id=current_user.id,
        role=MessageRole.USER,
        content=message_data.content
    )
    db.add(user_message)
    db.commit()
    db.refresh(user_message)
    
    # Get recent conversation history for context
    conversation_history = fetch_chat_history(db, current_user.id, exclude_last=True)
    
    orchestrator = QueryOrchestrator(
        llm_provider=_get_llm_provider(),
        agent_registry=get_agent_registry(),
        db=db,
    )

    # Process query with verification
    try:
        verified_response = await orchestrator.process_query_verified(
            user=current_user,
            query=message_data.content,
            conversation_history=conversation_history
        )
        assistant_content = verified_response.content
        
        # Extract verification data
        provenance_summary = verified_response.provenance.get_ui_summary()
        
    except Exception as e:
        print(f"Error processing verified query: {str(e)}")
        assistant_content = (
            "Desculpe, ocorreu um erro ao processar sua pergunta. "
            "Por favor, tente novamente ou reformule sua pergunta."
        )
        # Create empty verification for error case
        verified_response = None
        provenance_summary = {
            "badges": [],
            "warnings": [{"type": "error", "message": "Erro ao processar", "icon": "⚠️"}],
            "confidence": 0.0,
            "verified": False
        }
    
    # Save assistant message
    assistant_message = ChatMessage(
        user_id=current_user.id,
        role=MessageRole.ASSISTANT,
        content=assistant_content
    )
    db.add(assistant_message)
    db.commit()
    db.refresh(assistant_message)
    
    # Increment usage counter
    subscription_service.increment_usage(current_user.id)
    
    # Build response
    if verified_response:
        verification = VerificationMetadata(
            is_verified=verified_response.is_verified,
            confidence_score=verified_response.confidence_score,
            warnings=verified_response.warnings,
            providers_used=verified_response.providers_used
        )
        metadata = ResponseMetadata(
            tool_calls=verified_response.tool_calls_made,
            execution_time_ms=verified_response.execution_time_ms
        )
    else:
        verification = VerificationMetadata(
            is_verified=False,
            confidence_score=0.0,
            warnings=["Erro ao processar a consulta"],
            providers_used=[]
        )
        metadata = ResponseMetadata(
            tool_calls=[],
            execution_time_ms=0
        )
    
    return VerifiedChatResponse(
        user_message=ChatMessageResponse.model_validate(user_message),
        assistant_message=ChatMessageResponse.model_validate(assistant_message),
        verification=verification,
        provenance=ProvenanceSummary(
            badges=provenance_summary.get("badges", []),
            warnings=provenance_summary.get("warnings", []),
            confidence=provenance_summary.get("confidence", 0.0),
            verified=provenance_summary.get("verified", False)
        ),
        metadata=metadata
    )
