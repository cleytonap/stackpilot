"""Application Configuration"""
from typing import List, Union
from pydantic_settings import BaseSettings
from pydantic import field_validator, Field


class Settings(BaseSettings):
    """Application settings"""
    
    # Application
    APP_NAME: str = "StackPilot API"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = True
    
    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    
    # Database
    DATABASE_URL: str = "postgresql://stackpilot:stackpilot_dev_password@postgres:5432/stackpilot"
    
    # Redis
    REDIS_URL: str = "redis://redis:6379/0"
    
    # Security
    SECRET_KEY: str = "dev-secret-key-change-in-production-min-32-chars"
    ENCRYPTION_KEY: str = "dev-encryption-key-16chars"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440  # 24 hours

    # Conversation History
    HISTORY_FETCH_LIMIT: int = 50    # mensagens a buscar no DB (generoso)
    HISTORY_MAX_TOKENS: int = 4000   # budget de tokens para o LLM (~4 chars/token)
    HISTORY_MAX_AGE_DAYS: int = 30   # janela temporal; 0 = sem limite

    # CORS - aceita string separada por vírgula ou lista
    ALLOWED_ORIGINS: str = "http://localhost:3000,http://localhost:8000"
    
    @property
    def origins_list(self) -> List[str]:
        """Retorna ALLOWED_ORIGINS como lista"""
        if not self.ALLOWED_ORIGINS:
            return ["http://localhost:3000", "http://localhost:8000"]
        return [origin.strip() for origin in self.ALLOWED_ORIGINS.split(",") if origin.strip()]
    
    # LLM Configuration
    LLM_PROVIDER: str = "claude"  # "claude", "openai", or "gemini"
    LLM_MODEL: str = ""  # Leave empty to use provider default
    DEFAULT_LLM_TEMPERATURE: float = 0.2  # Low value for operational agents; override per workspace via AIConfig.temperature
    ANTHROPIC_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
    GOOGLE_API_KEY: str = ""  # For Google Gemini

    # Eval Judge Configuration
    EVAL_JUDGE_MODEL: str = "claude-3-haiku-20240307"  # Model for LLM-as-Judge evaluations
    
    # Google OAuth Configuration
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = "http://localhost:8000/api/v1/oauth/google/callback"

    # PagBank OAuth Configuration (optional — falls back to API key if unset)
    PAGSEGURO_CLIENT_ID: str = ""
    PAGSEGURO_CLIENT_SECRET: str = ""
    PAGSEGURO_REDIRECT_URI: str = "http://localhost:8000/api/v1/oauth/pagseguro/callback"

    # MercadoPago OAuth Configuration (optional — falls back to API key if unset)
    MERCADOPAGO_CLIENT_ID: str = ""
    MERCADOPAGO_CLIENT_SECRET: str = ""
    MERCADOPAGO_REDIRECT_URI: str = "http://localhost:8000/api/v1/oauth/mercadopago/callback"

    # Conta Azul OAuth Configuration
    CONTAAZUL_CLIENT_ID: str = ""
    CONTAAZUL_CLIENT_SECRET: str = ""
    CONTAAZUL_REDIRECT_URI: str = "http://localhost:8000/api/v1/oauth/contaazul/callback"
    
    # Frontend URL for email links
    FRONTEND_URL: str = "http://localhost:3000"

    # SendGrid
    SENDGRID_API_KEY: str = ""
    SENDGRID_FROM_EMAIL: str = "noreply@stackpilot-ai.com"
    
    # reCAPTCHA
    RECAPTCHA_SECRET_KEY: str = ""  # Google reCAPTCHA v2 secret key

    # Provider restrictions for non-admin users (empty = no restriction)
    USER_ALLOWED_PROVIDERS: str = "asaas,mercadopago,google_calendar,contaazul,rdstation_crm,rdstation_marketing"

    # Audit
    AUDIT_TOOL_CALLS: bool = True  # Log every tool call to usage_log for admin audit

    # GroundingGuard enforcement mode: off | log | reprompt (default: log)
    # log = run check, log on FAIL, never block. Use to calibrate before enabling reprompt.
    GROUNDING_ENFORCEMENT: str = "log"

    # Audio Transcription
    AUDIO_TRANSCRIPTION_PROVIDER: str = "openai"  # Future: "google", "deepgram"
    AUDIO_MAX_DURATION_SECONDS: int = 300  # 5 minutes

    # Analytics (PostHog or compatible)
    POSTHOG_API_KEY: str = ""
    POSTHOG_HOST: str = "https://us.i.posthog.com"

    # Slack — feedback webhook
    SLACK_FEEDBACK_WEBHOOK_URL: str = ""

    # Billing — provider selection and credentials for receiving payments
    BILLING_PROVIDER: str = "mercadopago"  # "mercadopago" | "stripe" | "manual"
    BILLING_MERCADOPAGO_ACCESS_TOKEN: str = ""  # Access token da conta do StackPilot (para receber)
    BILLING_WEBHOOK_SECRET: str = ""  # Para validar webhooks do provider

    # WhatsApp Flows
    WHATSAPP_ONBOARDING_FLOW_ID: str = "0000000000000000"  # Flow ID do onboarding publicado na Meta
    
    class Config:
        case_sensitive = True
        env_file = ".env"
        extra = "ignore"


# Global settings instance
settings = Settings()
