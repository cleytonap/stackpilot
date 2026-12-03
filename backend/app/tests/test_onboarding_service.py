"""
Testes do OnboardingService — fluxo de onboarding via WhatsApp.

Verifica:
- Detecção de necessidade de onboarding
- Transição completa de estados
- Validação de e-mail
- Tratamento de inputs inválidos
- Criação de User e vinculação ao Contact
- Geração de link seguro
- Fluxo de skip/pular

NOTA: process_step() retorna ChannelResponse — comparar via .content
"""

import pytest
from unittest.mock import patch, MagicMock, AsyncMock
from datetime import datetime

from app.channels.onboarding_service import (
    OnboardingService, OnboardingState,
    WELCOME_MSG, INVALID_EMAIL_MSG, EMAIL_TAKEN_MSG, COMPANY_MSG,
    build_invalid_menu_msg, SKIP_MSG, WAITING_TOKEN_MSG,
)


class FakeMessage:
    """Simula uma ChannelMessage para testes."""
    def __init__(self, content: str):
        self.content = content


# ─── is_onboarding_needed ───────────────────────────────────────

class TestIsOnboardingNeeded:

    def test_returns_true_for_contact_without_user(self, db, create_contact):
        """Contato sem user_id precisa de onboarding."""
        contact = create_contact(user_id=None)
        service = OnboardingService(db)
        assert service.is_onboarding_needed(contact) is True

    def test_returns_false_for_contact_with_user_and_completed_state(self, db, create_contact, create_user):
        """Contato com user_id e estado COMPLETED não precisa de onboarding."""
        user = create_user()
        contact = create_contact(
            user_id=user.id,
            collected_data={"onboarding_state": "completed"},
        )
        service = OnboardingService(db)
        assert service.is_onboarding_needed(contact) is False

    def test_returns_true_for_contact_with_user_but_incomplete_state(self, db, create_contact, create_user):
        """Contato tem user_id mas onboarding não concluído — ainda precisa continuar."""
        user = create_user()
        # user_id setado na etapa de e-mail, mas estado ainda é awaiting_company
        contact = create_contact(
            user_id=user.id,
            collected_data={"onboarding_state": "awaiting_company"},
        )
        service = OnboardingService(db)
        assert service.is_onboarding_needed(contact) is True

    def test_returns_false_when_onboarding_completed(self, db, create_contact):
        """Contato que já completou onboarding (mas sem user) não repete."""
        contact = create_contact(
            collected_data={"onboarding_state": "completed"}
        )
        service = OnboardingService(db)
        assert service.is_onboarding_needed(contact) is False


# ─── State: NEW → AWAITING_NAME ─────────────────────────────────

class TestNewState:

    @pytest.mark.asyncio
    async def test_first_message_triggers_welcome(self, db, create_contact):
        """Primeira mensagem de número desconhecido retorna welcome."""
        contact = create_contact()
        service = OnboardingService(db)

        response = await service.process_step(contact, FakeMessage("Oi"))

        assert "StackPilot" in response.content
        data = contact.collected_data or {}
        # Com Flow configurado: envia Flow + estado flow_sent
        # Sem Flow: envia texto conversacional + estado awaiting_name
        if response.flow_data:
            assert data.get("onboarding_state") == "flow_sent"
            assert "flow_id" in response.flow_data
        else:
            assert "chamar" in response.content
            assert data.get("onboarding_state") == "awaiting_name"


# ─── State: AWAITING_NAME → AWAITING_EMAIL ──────────────────────

class TestNameState:

    @pytest.mark.asyncio
    async def test_valid_name_advances_to_email(self, db, create_contact):
        """Nome válido avança para pedir e-mail."""
        contact = create_contact(
            collected_data={"onboarding_state": "awaiting_name"}
        )
        service = OnboardingService(db)

        response = await service.process_step(contact, FakeMessage("João Silva"))

        assert "e-mail" in response.content.lower()
        data = contact.collected_data
        assert data["onboarding_state"] == "awaiting_email"
        assert data["name"] == "João Silva"
        assert contact.name == "João Silva"

    @pytest.mark.asyncio
    async def test_short_name_rejected(self, db, create_contact):
        """Nome muito curto é rejeitado."""
        contact = create_contact(
            collected_data={"onboarding_state": "awaiting_name"}
        )
        service = OnboardingService(db)

        response = await service.process_step(contact, FakeMessage("J"))

        assert "mínimo" in response.content.lower() or "nome" in response.content.lower()
        data = contact.collected_data
        assert data["onboarding_state"] == "awaiting_name"  # Não avançou


# ─── State: AWAITING_EMAIL → AWAITING_COMPANY ───────────────────

class TestEmailState:

    @pytest.mark.asyncio
    async def test_valid_email_creates_user(self, db, create_contact):
        """E-mail válido cria User e avança para empresa."""
        contact = create_contact(
            collected_data={"onboarding_state": "awaiting_email", "name": "João Silva"}
        )
        service = OnboardingService(db)

        with patch("app.services.workspace_service.create_default_workspace_for_user"):
            response = await service.process_step(
                contact, FakeMessage("joao@empresa.com")
            )

        assert "conta" in response.content.lower() or "empresa" in response.content.lower()
        data = contact.collected_data
        assert data["onboarding_state"] == "awaiting_company"
        assert data["email"] == "joao@empresa.com"
        assert contact.user_id is not None

    @pytest.mark.asyncio
    async def test_invalid_email_rejected(self, db, create_contact):
        """E-mail inválido é rejeitado."""
        contact = create_contact(
            collected_data={"onboarding_state": "awaiting_email", "name": "João"}
        )
        service = OnboardingService(db)

        response = await service.process_step(contact, FakeMessage("nao-e-email"))

        assert response.content == INVALID_EMAIL_MSG
        data = contact.collected_data
        assert data["onboarding_state"] == "awaiting_email"

    @pytest.mark.asyncio
    async def test_duplicate_email_rejected(self, db, create_contact, create_user):
        """E-mail já cadastrado inicia fluxo de vinculação por código."""
        existing = create_user(email="existente@test.com")
        contact = create_contact(
            collected_data={"onboarding_state": "awaiting_email", "name": "João"}
        )
        service = OnboardingService(db)

        response = await service.process_step(
            contact, FakeMessage("existente@test.com")
        )

        assert response.content == EMAIL_TAKEN_MSG.format(email="existente@test.com")
        data = contact.collected_data
        assert data["onboarding_state"] == "awaiting_link_code"


# ─── State: AWAITING_LINK_CODE ───────────────────────────────────

class TestLinkCodeState:

    @pytest.mark.asyncio
    async def test_valid_code_links_account_and_shows_menu(self, db, create_contact, create_user):
        """Código correto vincula WhatsApp e leva ao menu de integrações (não direto ao COMPLETED)."""
        existing = create_user(email="owner@test.com")
        contact = create_contact(
            collected_data={
                "onboarding_state": "awaiting_link_code",
                "name": "Carlos",
                "link_email": "owner@test.com",
                "link_user_id": existing.id,
                "link_code": "123456",
            }
        )
        service = OnboardingService(db)

        response = await service.process_step(contact, FakeMessage("123456"))

        # Deve ir para o menu, não direto ao COMPLETED
        data = contact.collected_data
        assert data["onboarding_state"] == "showing_menu"
        assert contact.user_id == existing.id
        assert response.buttons is not None and len(response.buttons) > 0
        # Nome do usuário deve ser atualizado com o nome informado no onboarding
        assert existing.full_name == "Carlos"
        # Mensagem deve conter o nome e guiar para integrações
        assert "Carlos" in response.content
        assert "conectar" in response.content.lower() or "copiloto" in response.content.lower()

    @pytest.mark.asyncio
    async def test_invalid_code_rejected(self, db, create_contact, create_user):
        """Código incorreto é rejeitado e mantém estado."""
        existing = create_user(email="owner@test.com")
        contact = create_contact(
            collected_data={
                "onboarding_state": "awaiting_link_code",
                "name": "Carlos",
                "link_email": "owner@test.com",
                "link_user_id": existing.id,
                "link_code": "123456",
            }
        )
        service = OnboardingService(db)

        response = await service.process_step(contact, FakeMessage("999999"))

        data = contact.collected_data
        assert data["onboarding_state"] == "awaiting_link_code"
        assert contact.user_id is None


# ─── State: AWAITING_COMPANY → SHOWING_MENU ─────────────────────

class TestCompanyState:

    @pytest.mark.asyncio
    async def test_company_name_saved(self, db, create_contact, create_user):
        """Nome da empresa é salvo e avança para menu."""
        user = create_user(email="owner@test.com")
        contact = create_contact(
            user_id=user.id,
            collected_data={
                "onboarding_state": "awaiting_company",
                "name": "João Silva",
            },
        )
        service = OnboardingService(db)

        response = await service.process_step(
            contact, FakeMessage("Empresa XYZ Ltda")
        )

        # Menu usa botões interativos — verificar pelo conteúdo e pelos buttons
        assert "conectar" in response.content.lower()
        assert response.buttons is not None and len(response.buttons) > 0
        data = contact.collected_data
        assert data["onboarding_state"] == "showing_menu"
        assert data["company_name"] == "Empresa XYZ Ltda"

    @pytest.mark.asyncio
    async def test_skip_company(self, db, create_contact, create_user):
        """Pular empresa avança para menu."""
        user = create_user(email="owner@test.com")
        contact = create_contact(
            user_id=user.id,
            collected_data={
                "onboarding_state": "awaiting_company",
                "name": "João",
            },
        )
        service = OnboardingService(db)

        response = await service.process_step(contact, FakeMessage("pular"))

        assert "conectar" in response.content.lower()
        assert response.buttons is not None
        data = contact.collected_data
        assert data["onboarding_state"] == "showing_menu"


# ─── State: SHOWING_MENU ────────────────────────────────────────

class TestMenuState:

    @pytest.mark.asyncio
    async def test_choose_asaas_generates_link(self, db, create_contact, create_user):
        """Escolher Asaas (opção 1) gera link seguro."""
        user = create_user(email="owner@test.com")
        contact = create_contact(
            user_id=user.id,
            collected_data={
                "onboarding_state": "showing_menu",
                "name": "João",
            },
        )
        service = OnboardingService(db)

        response = await service.process_step(contact, FakeMessage("1"))

        assert "/connect/" in response.content
        assert "Asaas" in response.content or "asaas" in response.content.lower()
        data = contact.collected_data
        assert data["onboarding_state"] == "awaiting_token_submission"
        assert data["chosen_integration"] == "asaas"

    @pytest.mark.asyncio
    async def test_choose_skip_completes(self, db, create_contact, create_user):
        """Escolher 'depois' (opção 7) completa o onboarding."""
        user = create_user(email="owner@test.com")
        contact = create_contact(
            user_id=user.id,
            collected_data={
                "onboarding_state": "showing_menu",
                "name": "João",
            },
        )
        service = OnboardingService(db)

        # "depois" and "7" are the skip options in the new menu
        response = await service.process_step(contact, FakeMessage("depois"))

        assert response.content == SKIP_MSG
        data = contact.collected_data
        assert data["onboarding_state"] == "completed"

    @pytest.mark.asyncio
    async def test_invalid_menu_choice(self, db, create_contact, create_user):
        """Escolha inválida no menu pede para repetir."""
        user = create_user(email="owner@test.com")
        contact = create_contact(
            user_id=user.id,
            collected_data={
                "onboarding_state": "showing_menu",
                "name": "João",
            },
        )
        service = OnboardingService(db)

        # "xablau" is not a recognized provider
        response = await service.process_step(contact, FakeMessage("xablau"))

        assert response.content == build_invalid_menu_msg()
        data = contact.collected_data
        assert data["onboarding_state"] == "showing_menu"  # Não mudou


# ─── State: AWAITING_TOKEN_SUBMISSION ────────────────────────────

class TestAwaitingTokenState:

    @pytest.mark.asyncio
    async def test_new_link_regenerates(self, db, create_contact, create_user):
        """Pedir 'novo link' gera novo token."""
        user = create_user(email="owner@test.com")
        contact = create_contact(
            user_id=user.id,
            collected_data={
                "onboarding_state": "awaiting_token_submission",
                "name": "João",
                "chosen_integration": "asaas",
                "connect_token_id": "old-token-id",
            },
        )
        service = OnboardingService(db)

        response = await service.process_step(contact, FakeMessage("novo link"))

        assert "/connect/" in response.content
        data = contact.collected_data
        assert data["connect_token_id"] != "old-token-id"

    @pytest.mark.asyncio
    async def test_skip_during_token_wait(self, db, create_contact, create_user):
        """Pular durante espera do token completa onboarding."""
        user = create_user(email="owner@test.com")
        contact = create_contact(
            user_id=user.id,
            collected_data={
                "onboarding_state": "awaiting_token_submission",
                "name": "João",
                "chosen_integration": "asaas",
            },
        )
        service = OnboardingService(db)

        response = await service.process_step(contact, FakeMessage("pular"))

        assert response.content == SKIP_MSG
        data = contact.collected_data
        assert data["onboarding_state"] == "completed"

    @pytest.mark.asyncio
    async def test_random_message_during_wait(self, db, create_contact, create_user):
        """Mensagem aleatória durante espera mostra aguardando."""
        user = create_user(email="owner@test.com")
        contact = create_contact(
            user_id=user.id,
            collected_data={
                "onboarding_state": "awaiting_token_submission",
                "name": "João",
                "chosen_integration": "asaas",
            },
        )
        service = OnboardingService(db)

        response = await service.process_step(contact, FakeMessage("qualquer coisa"))

        assert response.content == WAITING_TOKEN_MSG

    @pytest.mark.asyncio
    async def test_token_used_completes_onboarding(self, db, create_contact, create_user):
        """Se o token já foi usado via web, completa o onboarding."""
        from app.models.connect_token import ConnectToken

        user = create_user(email="owner@test.com")
        token = ConnectToken.create(user_id=user.id, provider="asaas")
        token.used = True
        token.used_at = datetime.utcnow()
        db.add(token)
        db.flush()

        contact = create_contact(
            user_id=user.id,
            collected_data={
                "onboarding_state": "awaiting_token_submission",
                "name": "João",
                "chosen_integration": "asaas",
                "connect_token_id": token.id,
            },
        )
        service = OnboardingService(db)

        response = await service.process_step(contact, FakeMessage("pronto"))

        assert "conectado" in response.content.lower() or "sucesso" in response.content.lower()
        data = contact.collected_data
        assert data["onboarding_state"] == "completed"


# ─── Full flow ───────────────────────────────────────────────────

class TestFullFlow:
    """Teste end-to-end do fluxo completo de onboarding (texto, sem Flow)."""

    @pytest.mark.asyncio
    async def test_complete_flow(self, db, create_contact):
        """Fluxo completo conversacional: Oi → nome → email → empresa → menu → link."""
        contact = create_contact()
        service = OnboardingService(db)

        # Forçar fallback conversacional (sem Flow ID)
        with patch("app.channels.onboarding_service.settings") as mock_settings:
            mock_settings.WHATSAPP_ONBOARDING_FLOW_ID = ""
            mock_settings.FRONTEND_URL = "http://localhost:3000"
            mock_settings.SENDGRID_API_KEY = ""
            mock_settings.USER_ALLOWED_PROVIDERS = "asaas,mercadopago,google_calendar,contaazul"

            # Step 1: Primeira mensagem → welcome texto
            r1 = await service.process_step(contact, FakeMessage("Oi"))
            assert "StackPilot" in r1.content
            assert "chamar" in r1.content

            # Step 2: Nome → pede email
            r2 = await service.process_step(contact, FakeMessage("Maria Santos"))
            assert "e-mail" in r2.content.lower()

            # Step 3: Email → cria conta, pede empresa
            with patch("app.services.workspace_service.create_default_workspace_for_user"):
                r3 = await service.process_step(
                    contact, FakeMessage("maria@empresa.com")
                )
            assert "empresa" in r3.content.lower()
            assert contact.user_id is not None

            # Step 4: Empresa → mostra menu (com botões interativos)
            r4 = await service.process_step(
                contact, FakeMessage("Santos Ltda")
            )
            assert "conectar" in r4.content.lower()
            assert r4.buttons is not None

            # Step 5: Escolhe Asaas → gera link
            r5 = await service.process_step(contact, FakeMessage("1"))
            assert "/connect/" in r5.content

            data = contact.collected_data
            assert data["onboarding_state"] == "awaiting_token_submission"
            assert data["chosen_integration"] == "asaas"
