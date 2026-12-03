"""Usage Log Model for tracking API and LLM usage"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Float, ForeignKey, Text, Index, JSON
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import TypeDecorator
from sqlalchemy.orm import relationship
from app.db.base import Base
import enum


class _JSONBCompat(TypeDecorator):
    """JSONB on PostgreSQL, JSON elsewhere (e.g. SQLite in tests)."""
    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(JSONB())
        return dialect.type_descriptor(JSON())


class UsageType(str, enum.Enum):
    """Types of usage to track"""
    LLM_PROMPT = "llm_prompt"           # LLM API calls
    AGENT_ACTION = "agent_action"       # Agent executions
    API_REQUEST = "api_request"         # External API requests
    LOGIN = "login"                     # User logins
    CHAT_MESSAGE = "chat_message"       # Chat messages sent


class UsageLog(Base):
    """
    Tracks all system usage for analytics and billing.
    
    Used for:
    - LLM token consumption tracking
    - API usage monitoring
    - User activity analytics
    - Billing calculations
    """
    
    __tablename__ = "usage_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    # nullable=True since WhatsApp interactions have no authenticated user
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    # Multi-channel attribution
    contact_id = Column(Integer, ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True, index=True)
    channel_id = Column(Integer, ForeignKey("channels.id", ondelete="SET NULL"), nullable=True, index=True)
    
    # Usage type and details
    usage_type = Column(String(50), nullable=False, index=True)
    provider = Column(String(50), nullable=True)  # e.g., "openai", "anthropic", "asaas"
    action = Column(String(100), nullable=True)   # e.g., "chat_completion", "list_customers"
    
    # Token tracking (for LLM calls)
    input_tokens = Column(Integer, default=0)
    output_tokens = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)
    
    # Cost tracking
    cost_usd = Column(Float, default=0.0)  # Estimated cost in USD
    
    # Request details
    model = Column(String(50), nullable=True)  # e.g., "gpt-4", "claude-3"
    request_duration_ms = Column(Integer, default=0)
    status = Column(String(20), default="success")  # success, error, timeout
    error_message = Column(Text, nullable=True)
    
    # Extra data
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(String(255), nullable=True)
    extra_data = Column(Text, nullable=True)  # JSON string for additional data
    # Provider-specific metadata: Anthropic cache hits, OpenAI reasoning tokens, etc.
    provider_metadata = Column(_JSONBCompat, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    
    # Relationships
    user = relationship("User", backref="usage_logs")
    contact = relationship("Contact", foreign_keys=[contact_id])
    channel = relationship("Channel", foreign_keys=[channel_id])

    # Indexes for common queries
    __table_args__ = (
        Index('ix_usage_logs_user_date', 'user_id', 'created_at'),
        Index('ix_usage_logs_type_date', 'usage_type', 'created_at'),
        Index('ix_usage_logs_contact_date', 'contact_id', 'created_at'),
        Index('ix_usage_logs_channel_date', 'channel_id', 'created_at'),
    )
    
    def __repr__(self):
        return f"<UsageLog(id={self.id}, user_id={self.user_id}, type={self.usage_type})>"


class SystemStats(Base):
    """
    Aggregated system statistics stored daily.
    
    Pre-computed metrics for faster dashboard loading.
    """
    
    __tablename__ = "system_stats"
    
    id = Column(Integer, primary_key=True, index=True)
    date = Column(DateTime, nullable=False, unique=True, index=True)
    
    # User metrics
    total_users = Column(Integer, default=0)
    active_users = Column(Integer, default=0)  # Users with activity in last 24h
    new_users = Column(Integer, default=0)
    
    # Usage metrics
    total_prompts = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)
    total_api_calls = Column(Integer, default=0)
    
    # Cost metrics
    total_cost_usd = Column(Float, default=0.0)
    
    # Provider breakdown (JSON)
    provider_usage = Column(Text, nullable=True)  # JSON: {"openai": 1000, "anthropic": 500}
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f"<SystemStats(date={self.date})>"
