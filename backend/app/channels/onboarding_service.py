"""
OnboardingService - Fluxo de onboarding conversacional via WhatsApp

Quando um número desconhecido manda mensagem, guia o empresário pelo cadastro:
1. Coleta nome
2. Coleta e-mail → cria User + Workspace
3. Pergunta nome da empresa (opcional)
4. Mostra menu de integrações (com botões interativos)
5. Gera link seguro para conexão de API key

O estado é persistido em contact.collected_data (campo JSON).
"""

import re
import secrets
import logging
from enum import Enum
from typing import Optional
from datetime import datetime

from sqlalchemy.orm import Session

from app.models.contact import Contact
from app.models.user import User
from app.models.connect_token import ConnectToken
from app.core.config import settings
from app.channels.base import ChannelResponse
from app.channels.integration_flow_service import (
    PROVIDER_ALIASES,
    generate_connect_link,
)

logger = logging.getLogger(__name__)


class OnboardingState(str, Enum):
    """Estados do fluxo de onboarding."""
    NEW = "new"
    FLOW_SENT = "flow_sent"  # WhatsApp Flow enviado, aguardando resposta
    AWAITING_NAME = "awaiting_name"
    AWAITING_EMAIL = "awaiting_email"
    AWAITING_LINK_CODE = "awaiting_link_code"
    AWAITING_COMPANY = "awaiting_company"
    SHOWING_MENU = "showing_menu"
    AWAITING_TOKEN_SUBMISSION = "awaiting_token_submission"
    COMPLETED = "completed"


# ---------------------------------------------------------------------------
# Mensagens do bot — personalidade, calor humano, clareza
# ---------------------------------------------------------------------------

WELCOME_MSG = (
    "👋 Olá! Sou o *StackPilot*, seu copiloto de negócios.\n\n"
    "Consulte financeiro, agenda e CRM direto aqui no WhatsApp "
    "— sem abrir nenhum app, sem dashboard.\n\n"
    "Como posso te chamar?"
)

EMAIL_MSG = "Prazer, {name}! 🤝\nQual o seu *e-mail*? Vou criar sua conta agora:"

INVALID_EMAIL_MSG = (
    "Hmm, esse e-mail não parece válido. 🤔\n"
    "Pode enviar no formato *exemplo@empresa.com*?"
)

EMAIL_TAKEN_MSG = (
    "Esse e-mail já tem uma conta no StackPilot. 🔄\n\n"
    "Enviei um código de verificação para *{email}*.\n"
    "Digite o código de 6 dígitos aqui para vincular este WhatsApp à conta.\n\n"
    "Ou envie outro e-mail para criar uma conta nova:"
)

LINK_CODE_INVALID_MSG = (
    "Código inválido ou expirado. ❌\n\n"
    "Digite o código de 6 dígitos do e-mail.\n"
    "Para receber um novo código, envie *novo código*.\n"
    "Para usar outro e-mail, envie *outro email*."
)

LINK_CODE_SUCCESS_MSG = (
    "✅ WhatsApp vinculado{name_part}! 🎉\n\n"
    "Agora estou pronto pra ser seu copiloto — mas preciso de acesso às suas ferramentas "
    "pra te ajudar de verdade.\n\n"
    "Qual conectamos primeiro?\n\n"
    "Ou envie: _contaazul_, _pagseguro_, _rdstation_, _slack_, _depois_"
)

COMPANY_MSG = (
    "✅ Conta criada!\n\n"
    "Se quiser, me conta o *nome da sua empresa*:\n"
    "_(ou mande *pular* para continuar)_"
)

# Provider display info — single source of truth for menu rendering.
# Only providers listed in USER_ALLOWED_PROVIDERS will be shown.
_PROVIDER_CATALOG = [
    {"name": "asaas", "display": "Asaas", "desc": "gateway de pagamento"},
    {"name": "mercadopago", "display": "MercadoPago", "desc": "gateway de pagamento"},
    {"name": "google_calendar", "display": "Google Calendar", "desc": "agenda"},
    {"name": "contaazul", "display": "Conta Azul", "desc": "ERP financeiro"},
    {"name": "pagseguro", "display": "PagSeguro", "desc": "gateway de pagamento"},
    {"name": "rdstation_crm", "display": "RD Station CRM", "desc": "CRM de vendas"},
    {"name": "rdstation_marketing", "display": "RD Station Marketing", "desc": "automação de marketing"},
    {"name": "slack", "display": "Slack", "desc": "comunicação interna"},
]

_NUM_EMOJIS = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]


def _allowed_providers() -> list:
    """Return the catalog filtered by USER_ALLOWED_PROVIDERS."""
    raw = settings.USER_ALLOWED_PROVIDERS.strip()
    if not raw:
        return _PROVIDER_CATALOG  # no restriction
    allowed = {p.strip() for p in raw.split(",") if p.strip()}
    return [p for p in _PROVIDER_CATALOG if p["name"] in allowed]


def build_menu_msg(name: str) -> str:
    """Build the dynamic integration menu message."""
    providers = _allowed_providers()
    others = [p["display"].lower().replace(" ", "") for p in providers[3:]]  # beyond buttons
    extra = ", ".join(f"_{n}_" for n in others)
    suffix = f", {extra}" if extra else ""
    return (
        f"Ótimo, {name}! Agora a parte boa. 🚀\n\n"
        f"Qual ferramenta quer conectar primeiro?\n\n"
        f"Ou envie:{suffix}, _depois_"
    ) if suffix else (
        f"Ótimo, {name}! Agora a parte boa. 🚀\n\n"
        f"Qual ferramenta quer conectar primeiro?\n\n"
        f"Ou envie: _depois_ para configurar mais tarde"
    )


def build_menu_buttons() -> list:
    """Build WhatsApp interactive buttons (max 3) from allowed providers."""
    providers = _allowed_providers()
    return [{"id": p["name"], "title": p["display"]} for p in providers[:3]]


def build_invalid_menu_msg() -> str:
    """Build the numbered list of available providers."""
    providers = _allowed_providers()
    lines = ["Por favor, escolha uma das opções:\n"]
    for i, p in enumerate(providers):
        emoji = _NUM_EMOJIS[i] if i < len(_NUM_EMOJIS) else f"{i+1}."
        lines.append(f"{emoji} *{p['display']}* — {p['desc']}")
    lines.append(f"{_NUM_EMOJIS[len(providers)]} *depois* — configurar mais tarde")
    return "\n".join(lines)

SKIP_MSG = (
    "Sem problemas! Você pode conectar suas ferramentas a qualquer momento.\n\n"
    "É só me dizer:\n"
    "• *menu* — ver opções de integração\n"
    "• *ajuda* — ver o que posso fazer\n\n"
    "Estou aqui quando precisar! 🚀"
)

CONNECTED_MSG = (
    "✅ *{provider}* conectado!\n\n"
    "Agora experimente perguntar:\n"
    "• _Qual meu saldo?_\n"
    "• _Quem não pagou esse mês?_\n"
    "• _Mostre um resumo financeiro de hoje_\n\n"
    "🚀"
)

WAITING_TOKEN_MSG = (
    "Ainda aguardando você finalizar no link que enviei. 🔗\n\n"
    "Se precisar de um novo link, envie *novo link*.\n"
    "Se quiser pular por agora, envie *pular*."
)

# Regex para validação de e-mail
EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")


class OnboardingService:
    """Serviço de onboarding conversacional via WhatsApp."""

    def __init__(self, db: Session):
        self.db = db

    def is_onboarding_needed(self, contact: Contact) -> bool:
        """Verifica se o contato ainda está no fluxo de onboarding.

        Regras:
        - Estado COMPLETED → não precisa
        - user_id setado + estado NEW (sem onboarding_state explícito) → usuário legado
          linkado fora da state machine; tratar como concluído
        - Qualquer outro estado intermediário → ainda no fluxo
        - Sem user_id + estado NEW → contato novo, precisa de onboarding
        """
        state = self._get_state(contact)

        if state == OnboardingState.COMPLETED:
            logger.info(f"[OnboardingCheck] Contact {contact.id} state=completed → skip")
            return False

        # Usuário legado: tem user_id mas nunca passou pela state machine
        # (linked antes do onboarding ou via painel admin). Estado NEW com
        # collected_data sem chave "onboarding_state" é o sinal.
        if contact.user_id and state == OnboardingState.NEW:
            data = contact.collected_data or {}
            if "onboarding_state" not in data:
                logger.info(
                    f"[OnboardingCheck] Contact {contact.id} has user_id + no state → legacy, skip"
                )
                return False

        logger.info(f"[OnboardingCheck] Contact {contact.id} state={state} → onboarding needed")
        return True

    async def process_step(self, contact: Contact, message) -> ChannelResponse:
        """Processa mensagem no contexto do onboarding e retorna ChannelResponse."""
        state = self._get_state(contact)
        text = message.content.strip() if message.content else ""

        logger.info(
            f"[Onboarding] contact={contact.id} state={state} msg='{text[:50]}'"
        )

        # Detectar resposta de WhatsApp Flow (nfm_reply)
        flow_response = getattr(message, 'raw_data', {}).get('flow_response')
        if flow_response and isinstance(flow_response, dict):
            return self._handle_flow_response(contact, flow_response)

        if state == OnboardingState.NEW:
            return self._start_onboarding(contact)
        elif state == OnboardingState.FLOW_SENT:
            return self._handle_flow_sent_fallback(contact, text)
        elif state == OnboardingState.AWAITING_NAME:
            return self._handle_name(contact, text)
        elif state == OnboardingState.AWAITING_EMAIL:
            return self._handle_email(contact, text)
        elif state == OnboardingState.AWAITING_LINK_CODE:
            return self._handle_link_code(contact, text)
        elif state == OnboardingState.AWAITING_COMPANY:
            return self._handle_company(contact, text)
        elif state == OnboardingState.SHOWING_MENU:
            return self._handle_menu(contact, text)
        elif state == OnboardingState.AWAITING_TOKEN_SUBMISSION:
            return self._handle_awaiting_token(contact, text)
        else:
            return self._start_onboarding(contact)

    # ------------------------------------------------------------------
    # State machine
    # ------------------------------------------------------------------

    def _get_state(self, contact: Contact) -> OnboardingState:
        data = contact.collected_data or {}
        state_str = data.get("onboarding_state", OnboardingState.NEW.value)
        try:
            return OnboardingState(state_str)
        except ValueError:
            return OnboardingState.NEW

    def _set_state(self, contact: Contact, state: OnboardingState, **extra_data):
        data = dict(contact.collected_data or {})
        data["onboarding_state"] = state.value
        data.update(extra_data)
        contact.collected_data = data
        from sqlalchemy.orm.attributes import flag_modified
        flag_modified(contact, "collected_data")

        # Analytics: track completion
        if state == OnboardingState.COMPLETED:
            from app.services.analytics import get_analytics

            duration = None
            started_at = data.get("onboarding_started_at")
            if started_at:
                try:
                    started_dt = datetime.fromisoformat(started_at)
                    duration = int((datetime.utcnow() - started_dt).total_seconds() / 60)
                except Exception:
                    pass

            get_analytics().track(
                "onboarding_completed",
                user_id=str(contact.user_id or contact.channel_identifier),
                properties={"duration_minutes": duration, "signup_source": contact.signup_source},
            )

    # ------------------------------------------------------------------
    # Step handlers
    # ------------------------------------------------------------------

    def _start_onboarding(self, contact: Contact) -> ChannelResponse:
        """Inicia o onboarding — via WhatsApp Flow se configurado, senão texto."""
        flow_id = settings.WHATSAPP_ONBOARDING_FLOW_ID

        if flow_id:
            # Enviar WhatsApp Flow nativo
            self._set_state(
                contact,
                OnboardingState.FLOW_SENT,
                onboarding_started_at=datetime.utcnow().isoformat(),
            )

            from app.services.analytics import get_analytics
            get_analytics().track("onboarding_started", user_id=str(contact.channel_identifier))
            return ChannelResponse(
                content=(
                    "Sou o *StackPilot*, seu copiloto de negócios.\n\n"
                    "Consulte financeiro, agenda e CRM direto aqui no WhatsApp "
                    "— sem abrir nenhum app.\n\n"
                    "Crie sua conta em segundos:"
                ),
                flow_data={
                    "flow_id": flow_id,
                    "flow_cta": "Criar minha conta",
                    "screen": "ONBOARDING_SCREEN",
                    "header": "👋 Bem-vindo ao StackPilot!",
                    "footer": "StackPilot · Seu copiloto de negócios",
                },
            )

        # Fallback: onboarding conversacional texto-a-texto
        self._set_state(
            contact,
            OnboardingState.AWAITING_NAME,
            onboarding_started_at=datetime.utcnow().isoformat(),
        )

        from app.services.analytics import get_analytics
        get_analytics().track("onboarding_started", user_id=str(contact.channel_identifier))

        return ChannelResponse(content=WELCOME_MSG)

    def _handle_flow_response(self, contact: Contact, flow_data: dict) -> ChannelResponse:
        """Processa resposta do WhatsApp Flow (nfm_reply) com dados do formulário.

        flow_data contém os campos preenchidos: full_name, email, company_name.
        Cria User + Workspace e avança direto para o menu de integrações.
        """
        full_name = (flow_data.get("full_name") or "").strip()
        email = (flow_data.get("email") or "").strip().lower()
        company_name = (flow_data.get("company_name") or "").strip()

        logger.info(
            f"[Onboarding] Flow response for contact {contact.id}: "
            f"name='{full_name}', email='{email}', company='{company_name}'"
        )

        # Validação básica (o Flow já valida, mas defensive coding)
        if not full_name or not email or not EMAIL_REGEX.match(email):
            logger.warning("[Onboarding] Flow response missing required fields, falling back")
            self._set_state(contact, OnboardingState.AWAITING_NAME)
            return ChannelResponse(content=WELCOME_MSG)

        # Verificar se e-mail já existe
        existing_user = self.db.query(User).filter(User.email == email).first()
        if existing_user:
            # Vincular WhatsApp ao usuário existente via código
            code = f"{secrets.randbelow(1000000):06d}"
            contact.name = full_name
            self._set_state(
                contact,
                OnboardingState.AWAITING_LINK_CODE,
                name=full_name,
                link_email=email,
                link_user_id=existing_user.id,
                link_code=code,
            )
            self._send_link_code_email(existing_user, code)
            return ChannelResponse(content=EMAIL_TAKEN_MSG.format(email=email))

        # Criar User
        from app.core.security import get_password_hash

        user = User(
            email=email,
            hashed_password=get_password_hash(secrets.token_urlsafe(32)),
            full_name=full_name,
            whatsapp_phone=contact.channel_identifier,
            whatsapp_verified=True,
            whatsapp_verified_at=datetime.utcnow(),
            is_active=True,
            email_verified=False,
        )
        if company_name:
            user.company_name = company_name
        self.db.add(user)
        self.db.flush()

        # Criar workspace padrão
        from app.services.workspace_service import create_default_workspace_for_user
        create_default_workspace_for_user(self.db, user)

        if company_name:
            workspace = user.get_primary_workspace()
            if workspace:
                workspace.name = company_name

        # Vincular contact ao user
        contact.user_id = user.id
        contact.name = full_name

        self._set_state(
            contact,
            OnboardingState.SHOWING_MENU,
            name=full_name,
            email=email,
            company_name=company_name,
        )

        logger.info(
            f"[Onboarding] Created User {user.id} ({email}) via Flow for contact {contact.id}"
        )

        # Analytics: identify user (link phone → user_id)
        from app.services.analytics import get_analytics
        get_analytics().identify(
            str(user.id),
            traits={"phone": contact.channel_identifier, "email": email, "name": full_name},
        )

        first_name = full_name.split()[0] if full_name else ""
        return ChannelResponse(
            content=build_menu_msg(first_name),
            buttons=build_menu_buttons(),
        )

    def _handle_flow_sent_fallback(self, contact: Contact, text: str) -> ChannelResponse:
        """Usuário mandou texto enquanto Flow estava pendente.

        Isso pode acontecer se:
        - O Flow não abriu (app antigo, sem suporte a Flows)
        - O usuário ignorou o Flow e mandou texto
        - O usuário mandou uma mensagem antes de completar o Flow

        Redirecionamos para o onboarding texto-a-texto como fallback.
        """
        logger.info(
            f"[Onboarding] User sent text in FLOW_SENT state, "
            f"falling back to text onboarding for contact {contact.id}"
        )
        self._set_state(contact, OnboardingState.AWAITING_NAME)
        return ChannelResponse(content=WELCOME_MSG)

    def _handle_name(self, contact: Contact, text: str) -> ChannelResponse:
        name = text.strip()
        if len(name) < 2 or len(name) > 100:
            return ChannelResponse(
                content="Pode me enviar seu nome completo? (mínimo 2 caracteres)"
            )

        contact.name = name
        self._set_state(contact, OnboardingState.AWAITING_EMAIL, name=name)
        return ChannelResponse(content=EMAIL_MSG.format(name=name.split()[0]))

    def _handle_email(self, contact: Contact, text: str) -> ChannelResponse:
        email = text.strip().lower()

        if not EMAIL_REGEX.match(email):
            return ChannelResponse(content=INVALID_EMAIL_MSG)

        existing_user = self.db.query(User).filter(User.email == email).first()
        if existing_user:
            code = f"{secrets.randbelow(1000000):06d}"
            self._set_state(
                contact,
                OnboardingState.AWAITING_LINK_CODE,
                link_email=email,
                link_user_id=existing_user.id,
                link_code=code,
            )
            self._send_link_code_email(existing_user, code)
            return ChannelResponse(content=EMAIL_TAKEN_MSG.format(email=email))

        # Criar User sem senha — acesso exclusivo via WhatsApp na Wave 1
        from app.core.security import get_password_hash

        data = contact.collected_data or {}
        name = data.get("name", "")

        user = User(
            email=email,
            hashed_password=get_password_hash(secrets.token_urlsafe(32)),
            full_name=name,
            whatsapp_phone=contact.channel_identifier,
            whatsapp_verified=True,
            whatsapp_verified_at=datetime.utcnow(),
            is_active=True,
            email_verified=False,
        )
        self.db.add(user)
        self.db.flush()

        # Criar workspace padrão
        from app.services.workspace_service import create_default_workspace_for_user
        create_default_workspace_for_user(self.db, user)

        # Vincular contact ao user
        contact.user_id = user.id

        self._set_state(contact, OnboardingState.AWAITING_COMPANY, email=email)

        logger.info(
            f"[Onboarding] Created User {user.id} ({email}) for contact {contact.id}"
        )

        # Analytics: identify user (link phone → user_id)
        from app.services.analytics import get_analytics
        get_analytics().identify(
            str(user.id),
            traits={"phone": contact.channel_identifier, "email": email, "name": name},
        )

        return ChannelResponse(content=COMPANY_MSG)

    def _handle_link_code(self, contact: Contact, text: str) -> ChannelResponse:
        text_lower = text.lower().strip()
        data = contact.collected_data or {}

        if text_lower in ("novo código", "novo codigo", "reenviar"):
            email = data.get("link_email", "")
            user = self.db.query(User).filter(
                User.id == data.get("link_user_id")
            ).first()
            if user:
                code = f"{secrets.randbelow(1000000):06d}"
                self._set_state(
                    contact, OnboardingState.AWAITING_LINK_CODE, link_code=code
                )
                self._send_link_code_email(user, code)
                return ChannelResponse(
                    content=EMAIL_TAKEN_MSG.format(email=email)
                )

        if text_lower in ("outro email", "outro e-mail", "cancelar"):
            self._set_state(contact, OnboardingState.AWAITING_EMAIL)
            return ChannelResponse(
                content="Ok! Envie outro e-mail para criar uma nova conta:"
            )

        expected_code = data.get("link_code", "")
        if text.strip() == expected_code:
            user_id = data.get("link_user_id")
            user = self.db.query(User).filter(User.id == user_id).first()
            if user:
                user.whatsapp_phone = contact.channel_identifier
                user.whatsapp_verified = True
                user.whatsapp_verified_at = datetime.utcnow()
                contact.user_id = user.id
                # Atualizar nome do usuário com o nome informado no onboarding
                name = data.get("name", "")
                if name:
                    user.full_name = name
                # Vai para o menu de integrações — usuário existente pode não ter
                # credenciais ainda. Pode digitar "depois" para pular.
                self._set_state(contact, OnboardingState.SHOWING_MENU)
                logger.info(
                    f"[Onboarding] Linked WhatsApp to existing User {user.id} via code"
                )
                first_name = name.split()[0] if name else ""
                name_part = f", {first_name}" if first_name else ""
                return ChannelResponse(
                    content=LINK_CODE_SUCCESS_MSG.format(name_part=name_part),
                    buttons=build_menu_buttons(),
                )

        return ChannelResponse(content=LINK_CODE_INVALID_MSG)

    def _send_link_code_email(self, user: User, code: str) -> None:
        try:
            sendgrid_api_key = getattr(settings, "SENDGRID_API_KEY", None)
            if not sendgrid_api_key:
                logger.warning("[Onboarding] SendGrid not configured, skipping link code email")
                return

            subject = "Seu código de verificação — StackPilot"
            html_content = f"""
            <html>
            <body style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px;">
                <h1 style="color: #4F46E5;">StackPilot</h1>
                <h2>Olá, {user.full_name or "usuário"}!</h2>
                <p>Alguém solicitou a vinculação de um número WhatsApp à sua conta.</p>
                <p>Use o código abaixo no WhatsApp para confirmar:</p>
                <div style="text-align: center; margin: 30px 0;">
                    <span style="font-size: 36px; font-weight: bold; letter-spacing: 8px;
                                 color: #4F46E5;">{code}</span>
                </div>
                <p style="color: #666; font-size: 14px;">
                    Este código expira em 10 minutos.<br>
                    Se não foi você, ignore este e-mail.
                </p>
            </body>
            </html>
            """

            import sendgrid
            from sendgrid.helpers.mail import Mail

            sg = sendgrid.SendGridAPIClient(api_key=sendgrid_api_key)
            mail = Mail(
                from_email=getattr(
                    settings, "SENDGRID_FROM_EMAIL", "noreply@stackpilot-ai.com"
                ),
                to_emails=user.email,
                subject=subject,
                html_content=html_content,
            )
            sg.send(mail)
            logger.info(f"[Onboarding] Link code email sent to {user.email}")
        except Exception as e:
            logger.error(f"[Onboarding] Failed to send link code email: {e}")

    def _handle_company(self, contact: Contact, text: str) -> ChannelResponse:
        skip_words = {"pular", "skip", "próximo", "proximo", "não", "nao", "n"}

        if text.lower().strip() not in skip_words and len(text.strip()) >= 2:
            user = self.db.query(User).filter(User.id == contact.user_id).first()
            if user:
                user.company_name = text.strip()
                workspace = user.get_primary_workspace()
                if workspace:
                    workspace.name = text.strip()
            self._set_state(contact, OnboardingState.SHOWING_MENU, company_name=text.strip())
        else:
            self._set_state(contact, OnboardingState.SHOWING_MENU)

        data = contact.collected_data or {}
        first_name = (data.get("name", "") or "").split()[0]

        return ChannelResponse(
            content=build_menu_msg(first_name),
            buttons=build_menu_buttons(),
        )

    def _handle_menu(self, contact: Contact, text: str) -> ChannelResponse:
        from app.channels.integration_flow_service import resolve_provider
        provider = resolve_provider(text)

        if provider == "skip":
            self._set_state(contact, OnboardingState.COMPLETED)
            return ChannelResponse(content=SKIP_MSG)

        if provider:
            return self._generate_connect_link(contact, provider)

        return ChannelResponse(content=build_invalid_menu_msg())

    def _generate_connect_link(self, contact: Contact, provider: str) -> ChannelResponse:
        from app.agents.registry import get_agent_registry

        message, token_id = generate_connect_link(
            db=self.db,
            registry=get_agent_registry(),
            user_id=contact.user_id,
            provider=provider,
        )

        self._set_state(
            contact,
            OnboardingState.AWAITING_TOKEN_SUBMISSION,
            chosen_integration=provider,
            connect_token_id=token_id,
        )

        return ChannelResponse(content=message)

    def _handle_awaiting_token(self, contact: Contact, text: str) -> ChannelResponse:
        text_lower = text.lower().strip()

        if "novo link" in text_lower or "new link" in text_lower:
            data = contact.collected_data or {}
            provider = data.get("chosen_integration", "asaas")
            return self._generate_connect_link(contact, provider)

        if text_lower in ("pular", "skip", "depois", "7"):
            self._set_state(contact, OnboardingState.COMPLETED)
            return ChannelResponse(content=SKIP_MSG)

        if text_lower in ("menu", "voltar"):
            self._set_state(contact, OnboardingState.SHOWING_MENU)
            data = contact.collected_data or {}
            first_name = (data.get("name", "") or "").split()[0]
            return ChannelResponse(
                content=MENU_MSG.format(name=first_name),
                buttons=build_menu_buttons(),
            )

        # Verificar se o token já foi usado (conexão feita via web)
        data = contact.collected_data or {}
        token_id = data.get("connect_token_id")
        if token_id:
            token = self.db.query(ConnectToken).filter(
                ConnectToken.id == token_id
            ).first()
            if token and token.used:
                self._set_state(contact, OnboardingState.COMPLETED)
                provider_name = (
                    data.get("chosen_integration", "serviço")
                    .replace("_", " ")
                    .title()
                )
                return ChannelResponse(
                    content=CONNECTED_MSG.format(provider=provider_name)
                )

        return ChannelResponse(content=WAITING_TOKEN_MSG)

    def mark_onboarding_complete(self, contact: Contact, provider: str):
        """Chamado quando o token é usado via web — marca onboarding como completo."""
        self._set_state(contact, OnboardingState.COMPLETED)
        logger.info(
            f"[Onboarding] Completed for contact {contact.id} via {provider}"
        )
