"""
Usage Logger Service

Tracks all system usage for analytics, billing, and monitoring.
"""

import json
import logging
from datetime import datetime
from typing import Optional, Dict, Any
from sqlalchemy.orm import Session

from app.models.usage_log import UsageLog, UsageType

logger = logging.getLogger(__name__)


class UsageLogger:
    """
    Service for logging usage events.
    
    Usage:
        usage_logger = UsageLogger(db)
        usage_logger.log_llm_prompt(
            user_id=1,
            model="gpt-4",
            input_tokens=100,
            output_tokens=50,
            cost_usd=0.01
        )
    """
    
    def __init__(self, db: Session):
        self.db = db
    
    def log_llm_prompt(
        self,
        user_id: int,
        model: str,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cost_usd: float = 0.0,
        duration_ms: int = 0,
        provider: str = "openai",
        status: str = "success",
        error_message: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> UsageLog:
        """Log an LLM prompt/completion event"""
        return self._log(
            user_id=user_id,
            usage_type=UsageType.LLM_PROMPT.value,
            provider=provider,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=input_tokens + output_tokens,
            cost_usd=cost_usd,
            request_duration_ms=duration_ms,
            status=status,
            error_message=error_message,
            metadata=metadata
        )
    
    def log_agent_action(
        self,
        user_id: int,
        provider: str,
        action: str,
        duration_ms: int = 0,
        status: str = "success",
        error_message: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> UsageLog:
        """Log an agent action execution"""
        return self._log(
            user_id=user_id,
            usage_type=UsageType.AGENT_ACTION.value,
            provider=provider,
            action=action,
            request_duration_ms=duration_ms,
            status=status,
            error_message=error_message,
            metadata=metadata
        )
    
    def log_api_request(
        self,
        user_id: int,
        provider: str,
        action: str,
        duration_ms: int = 0,
        status: str = "success",
        error_message: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> UsageLog:
        """Log an external API request"""
        return self._log(
            user_id=user_id,
            usage_type=UsageType.API_REQUEST.value,
            provider=provider,
            action=action,
            request_duration_ms=duration_ms,
            status=status,
            error_message=error_message,
            metadata=metadata
        )
    
    def log_login(
        self,
        user_id: int,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None
    ) -> UsageLog:
        """Log a user login event"""
        return self._log(
            user_id=user_id,
            usage_type=UsageType.LOGIN.value,
            ip_address=ip_address,
            user_agent=user_agent
        )
    
    def log_chat_message(
        self,
        user_id: int,
        metadata: Optional[Dict[str, Any]] = None
    ) -> UsageLog:
        """Log a chat message sent"""
        return self._log(
            user_id=user_id,
            usage_type=UsageType.CHAT_MESSAGE.value,
            metadata=metadata
        )
    
    def _log(
        self,
        user_id: int,
        usage_type: str,
        provider: Optional[str] = None,
        action: Optional[str] = None,
        model: Optional[str] = None,
        input_tokens: int = 0,
        output_tokens: int = 0,
        total_tokens: int = 0,
        cost_usd: float = 0.0,
        request_duration_ms: int = 0,
        status: str = "success",
        error_message: Optional[str] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> UsageLog:
        """Internal method to create a usage log entry"""
        try:
            log = UsageLog(
                user_id=user_id,
                usage_type=usage_type,
                provider=provider,
                action=action,
                model=model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=total_tokens,
                cost_usd=cost_usd,
                request_duration_ms=request_duration_ms,
                status=status,
                error_message=error_message,
                ip_address=ip_address,
                user_agent=user_agent,
                extra_data=json.dumps(metadata) if metadata else None
            )
            
            self.db.add(log)
            self.db.commit()
            self.db.refresh(log)
            
            return log
        except Exception as e:
            logger.error(f"Error logging usage: {e}")
            self.db.rollback()
            raise


# Re-export for backward compatibility — canonical source is app.llm.pricing
from app.llm.pricing import calculate_cost as estimate_cost  # noqa: F401
