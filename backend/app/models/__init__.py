"""Models package"""
from app.models.user import User, UserRole
from app.models.api_credential import APICredential, APIProvider
from app.models.chat_message import ChatMessage, MessageRole
from app.models.lead import Lead, Invite, PasswordReset
from app.models.dashboard import Dashboard, Widget, DashboardShare, DashboardTemplate, WidgetType, MetricType
from app.models.usage_log import UsageLog, SystemStats, UsageType
from app.models.subscription import (
    Subscription, EmailVerification, PlanType, CompanySize, BusinessArea, PLAN_LIMITS
)
from app.models.workspace import (
    Workspace, WorkspaceMember, WorkspaceInvite, WorkspaceRole
)

# Multicanal models
from app.models.channel import Channel, ChannelType, ChannelProvider, ChannelStatus
from app.models.contact import Contact
from app.models.conversation import (
    Conversation, ConversationStatus, ConversationPriority,
    ConversationMessage, MessageDirection, MessageSender, MessageStatus
)
from app.models.ai_config import AIConfig, ToneOfVoice, ActionPolicy, ActionCategory
from app.models.knowledge_base import (
    KnowledgeDocument, KnowledgeChunk, DocumentType, DocumentStatus,
    INTEGRATION_CATEGORIES, get_integration_category, is_available_for_channel, get_allowed_actions_for_channel
)
from app.models.connect_token import ConnectToken
from app.models.user_feedback import UserFeedback
from app.models.query_trace import QueryTrace
from app.models.billing_event import BillingEvent

__all__ = [
    "User", "UserRole", "APICredential", "APIProvider", "ChatMessage", "MessageRole",
    "Lead", "Invite", "PasswordReset",
    "Dashboard", "Widget", "DashboardShare", "DashboardTemplate", "WidgetType", "MetricType",
    "UsageLog", "SystemStats", "UsageType",
    "Subscription", "EmailVerification", "PlanType", "CompanySize", "BusinessArea", "PLAN_LIMITS",
    "Workspace", "WorkspaceMember", "WorkspaceInvite", "WorkspaceRole",
    # Multicanal
    "Channel", "ChannelType", "ChannelProvider", "ChannelStatus",
    "Contact",
    "Conversation", "ConversationStatus", "ConversationPriority",
    "ConversationMessage", "MessageDirection", "MessageSender", "MessageStatus",
    "AIConfig", "ToneOfVoice", "ActionPolicy", "ActionCategory",
    # Knowledge Base
    "KnowledgeDocument", "KnowledgeChunk", "DocumentType", "DocumentStatus",
    "INTEGRATION_CATEGORIES", "get_integration_category", "is_available_for_channel", "get_allowed_actions_for_channel",
    # Connect (secure onboarding links)
    "ConnectToken",
    "UserFeedback",
    # Audit traces
    "QueryTrace",
    # Billing
    "BillingEvent",
]
