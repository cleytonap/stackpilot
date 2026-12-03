"""QueryTrace model — full interaction audit per user query.

Captures the complete flow: user question → tool calls (with API responses) →
LLM response. Enables admins to debug hallucinations by comparing raw API data
with what the LLM told the user.
"""

from datetime import datetime
from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey, Index, Integer, String, Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import TypeDecorator, JSON

from app.db.base import Base


class _JSONBCompat(TypeDecorator):
    """JSONB on PostgreSQL, JSON elsewhere (e.g. SQLite in tests)."""
    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(JSONB())
        return dialect.type_descriptor(JSON())


class QueryTrace(Base):
    """One row per user query — stores the full interaction trace."""

    __tablename__ = "query_traces"

    id = Column(Integer, primary_key=True, index=True)

    # ── Who asked ──────────────────────────────────────────────
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    contact_id = Column(Integer, ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True)
    channel_id = Column(Integer, ForeignKey("channels.id", ondelete="SET NULL"), nullable=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True)

    # ── What they asked ────────────────────────────────────────
    user_query = Column(Text, nullable=False)

    # ── What the system did (full trace) ───────────────────────
    # List of steps: [{"step": 1, "type": "user_query", ...}, {"step": 2, "type": "tool_call", "tool_name": ..., "arguments": ..., "result": ...}, ...]
    trace = Column(_JSONBCompat, nullable=False)

    # ── What the LLM responded ─────────────────────────────────
    response_content = Column(Text, nullable=False)

    # ── LLM metadata ──────────────────────────────────────────
    model = Column(String(100), nullable=True)
    llm_provider = Column(String(50), nullable=True)
    input_tokens = Column(Integer, default=0)
    output_tokens = Column(Integer, default=0)
    total_cost_usd = Column(Float, default=0.0)
    execution_time_ms = Column(Integer, default=0)
    rounds_executed = Column(Integer, default=0)
    llm_calls_count = Column(Integer, default=0)
    terminated_reason = Column(String(50), default="natural")

    # ── Tool summary ──────────────────────────────────────────
    tool_calls_made = Column(_JSONBCompat, default=list)
    providers_used = Column(_JSONBCompat, default=list)

    # ── Verification ──────────────────────────────────────────
    confidence_score = Column(Float, default=1.0)
    has_unverified_data = Column(Boolean, default=False)
    provenance_summary = Column(_JSONBCompat, nullable=True)

    # ── Status ────────────────────────────────────────────────
    is_failed = Column(Boolean, default=False)
    is_owner_channel = Column(Boolean, default=False)

    # ── Message links ─────────────────────────────────────────
    inbound_message_id = Column(Integer, ForeignKey("conversation_messages.id", ondelete="SET NULL"), nullable=True)
    outbound_message_id = Column(Integer, ForeignKey("conversation_messages.id", ondelete="SET NULL"), nullable=True)

    # ── Provider metadata (cache hits, etc.) ──────────────────
    provider_metadata = Column(_JSONBCompat, nullable=True)

    # ── Timestamps ────────────────────────────────────────────
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    __table_args__ = (
        Index("ix_query_traces_user_date", "user_id", "created_at"),
        Index("ix_query_traces_conversation", "conversation_id", "created_at"),
        Index("ix_query_traces_channel", "channel_id", "created_at"),
        Index("ix_query_traces_failed", "is_failed", "created_at"),
    )

    def __repr__(self):
        return (
            f"<QueryTrace(id={self.id}, user_id={self.user_id}, "
            f"query={self.user_query[:50]!r}...)>"
        )
