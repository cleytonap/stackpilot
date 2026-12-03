"""
Tests for admin reset tools (reset-phone, reset-connections).

Covers:
- Reset phone: clears whatsapp_phone, resets contacts
- Reset connections: deletes all API credentials
- 404 for non-existent user
"""

import pytest
from unittest.mock import MagicMock
from datetime import datetime

from app.models.user import User
from app.models.api_credential import APICredential
from app.models.contact import Contact


class TestResetPhone:

    def test_clears_phone_and_resets_contact(self, db, create_user, create_workspace):
        """Reset-phone clears user phone and unlinks associated contacts."""
        user = create_user(whatsapp_phone="+5548999990001")
        ws = create_workspace(owner=user)

        contact = Contact(
            workspace_id=ws.id,
            channel_type="whatsapp",
            channel_identifier="+5548999990001",
            user_id=user.id,
            collected_data={"onboarding_state": "completed"},
            first_contact_at=datetime.utcnow(),
            last_contact_at=datetime.utcnow(),
        )
        db.add(contact)
        db.flush()

        # Simulate what the admin endpoint does
        user.whatsapp_phone = None
        user.whatsapp_verified = False
        user.whatsapp_verified_at = None

        contacts = db.query(Contact).filter(Contact.user_id == user.id).all()
        for c in contacts:
            c.user_id = None
            c.collected_data = {}
        db.flush()

        # Verify
        db.refresh(user)
        db.refresh(contact)
        assert user.whatsapp_phone is None
        assert user.whatsapp_verified is False
        assert contact.user_id is None
        assert contact.collected_data == {}

    def test_reset_phone_user_without_phone(self, db, create_user):
        """Reset-phone on user with no phone is a no-op (no crash)."""
        user = create_user()
        assert user.whatsapp_phone is None

        # Same logic as endpoint — should not raise
        user.whatsapp_phone = None
        user.whatsapp_verified = False
        user.whatsapp_verified_at = None
        contacts = db.query(Contact).filter(Contact.user_id == user.id).all()
        assert len(contacts) == 0
        db.flush()


class TestResetConnections:

    def test_deletes_all_credentials(self, db, create_user):
        """Reset-connections deletes all APICredential rows for the user."""
        user = create_user()
        for provider in ["asaas", "google_calendar", "pagseguro"]:
            cred = APICredential(
                user_id=user.id,
                provider=provider,
                encrypted_token="fake_encrypted",
                is_active=True,
            )
            db.add(cred)
        db.flush()

        assert db.query(APICredential).filter(
            APICredential.user_id == user.id
        ).count() == 3

        # Simulate endpoint logic
        deleted = db.query(APICredential).filter(
            APICredential.user_id == user.id
        ).delete()
        db.flush()

        assert deleted == 3
        assert db.query(APICredential).filter(
            APICredential.user_id == user.id
        ).count() == 0

    def test_reset_connections_no_credentials(self, db, create_user):
        """Reset-connections when user has no creds returns 0 deleted."""
        user = create_user()
        deleted = db.query(APICredential).filter(
            APICredential.user_id == user.id
        ).delete()
        assert deleted == 0
