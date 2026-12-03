import pytest
from unittest.mock import patch, MagicMock, AsyncMock
from datetime import datetime

from app.channels.owner.owner_handler import OwnerBotHandler
from app.models.channel import Channel, ChannelStatus
from app.models.contact import Contact
from app.models.conversation import Conversation, ConversationStatus, MessageDirection, MessageSender
from app.channels.base import BaseChannelAdapter, ChannelMessage, ChannelResponse


@pytest.fixture
def mock_db():
    return MagicMock()


@pytest.fixture
def mock_adapter():
    adapter = MagicMock(spec=BaseChannelAdapter)
    adapter.send_typing_indicator = AsyncMock(return_value=True)
    adapter.mark_as_read = AsyncMock(return_value=True)
    adapter.send_reaction = AsyncMock(return_value=True)
    return adapter


@pytest.fixture
def sample_message():
    return ChannelMessage(
        channel_identifier="5548999999999",
        message_id="msg_123",
        content="Oi",
        sender_name="SME Owner"
    )


@pytest.fixture
def sample_channel():
    channel = Channel(
        id=4,
        workspace_id=1,  # StackPilot workspace
        status=ChannelStatus.ACTIVE,
        auto_reply_enabled=True,
        is_owner_channel=True
    )
    return channel


@pytest.mark.asyncio
async def test_process_message_inactive_channel(mock_db, mock_adapter, sample_message):
    channel = Channel(id=4, workspace_id=1, status=ChannelStatus.PAUSED)
    handler = OwnerBotHandler(mock_db)
    response = await handler.process_message(channel, mock_adapter, sample_message)
    assert response is None


@pytest.mark.asyncio
@patch("app.channels.onboarding_service.OnboardingService.is_onboarding_needed", return_value=True)
@patch("app.channels.onboarding_service.OnboardingService.process_step", new_callable=AsyncMock)
async def test_process_message_needs_onboarding(mock_process_step, mock_is_needed, mock_db, mock_adapter, sample_channel, sample_message):
    mock_process_step.return_value = ChannelResponse(content="Welcome to StackPilot Onboarding!")

    contact = Contact(id=1, workspace_id=1, user_id=None)

    handler = OwnerBotHandler(mock_db)
    handler._get_or_create_contact = MagicMock(return_value=contact)

    mock_quota_svc = AsyncMock()
    mock_quota_svc.is_duplicate = AsyncMock(return_value=False)
    handler._get_quota_service = MagicMock(return_value=mock_quota_svc)

    response = await handler.process_message(sample_channel, mock_adapter, sample_message)

    assert response is not None
    assert response.content == "Welcome to StackPilot Onboarding!"
    mock_process_step.assert_called_once_with(contact, sample_message)


@pytest.mark.asyncio
@patch("app.channels.onboarding_service.OnboardingService.is_onboarding_needed", return_value=False)
@patch("app.channels.owner.owner_handler.OwnerBotHandler._process_with_ai", new_callable=AsyncMock)
async def test_process_message_completed_onboarding_calls_ai(mock_process_ai, mock_is_needed, mock_db, mock_adapter, sample_channel, sample_message):
    mock_process_ai.return_value = ChannelResponse(content="AI Response for SME")

    contact = Contact(id=1, workspace_id=1, user_id=99)
    conversation = Conversation(id=1, workspace_id=1, channel_id=4, contact_id=1)

    handler = OwnerBotHandler(mock_db)
    handler._get_or_create_contact = MagicMock(return_value=contact)
    handler._get_or_create_conversation = MagicMock(return_value=conversation)
    handler._save_message = MagicMock()

    mock_quota_svc = AsyncMock()
    mock_quota_svc.is_duplicate = AsyncMock(return_value=False)
    handler._get_quota_service = MagicMock(return_value=mock_quota_svc)

    response = await handler.process_message(sample_channel, mock_adapter, sample_message)

    assert response is not None
    assert response.content == "AI Response for SME"
    mock_process_ai.assert_called_once_with(contact, conversation, sample_message)
    mock_adapter.send_typing_indicator.assert_called_once()


@pytest.mark.asyncio
async def test_process_with_ai_no_user_assigned(mock_db, sample_message):
    contact = Contact(id=1, workspace_id=1, user_id=None)
    conversation = Conversation(id=1)
    
    handler = OwnerBotHandler(mock_db)
    response = await handler._process_with_ai(contact, conversation, sample_message)
    
    assert response is not None
    assert "ainda está sendo configurada" in response.content


@pytest.mark.asyncio
async def test_process_with_ai_user_not_found(mock_db, sample_message):
    contact = Contact(id=1, workspace_id=1, user_id=99)
    conversation = Conversation(id=1)
    
    # DB mock returns None for User
    mock_db.query().filter().first.return_value = None
    
    handler = OwnerBotHandler(mock_db)
    response = await handler._process_with_ai(contact, conversation, sample_message)
    
    assert response is not None
    assert "Não consegui identificar sua conta" in response.content
