"""
AIConfig Model - Configuração da IA por Workspace

Define como o assistente IA deve se comportar, incluindo:
- Prompt personalizado
- Tom de voz
- Políticas de ação (o que pode/não pode fazer)
- Limites de segurança
"""

import enum
from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Enum, ForeignKey, Text, JSON, Float
from sqlalchemy.orm import relationship
from app.core.config import settings

from app.db.base import Base


class ToneOfVoice(str, enum.Enum):
    """Tom de voz do assistente"""
    FORMAL = "formal"
    CORDIAL = "cordial"
    CASUAL = "casual"
    PROFESSIONAL = "professional"


class ActionPolicy(str, enum.Enum):
    """Política para execução de ações"""
    AUTO = "auto"              # Executa automaticamente
    CONFIRM = "confirm"        # Pede confirmação do contato
    NOTIFY = "notify"          # Executa e notifica o dono
    BLOCKED = "blocked"        # Bloqueado


class ActionCategory(str, enum.Enum):
    """Categoria de ação para classificação de segurança"""
    READ = "read"        # Consulta - sempre seguro
    CREATE = "create"    # Criação - pode requerer confirmação
    MODIFY = "modify"    # Alteração - geralmente requer confirmação
    DELETE = "delete"    # Exclusão - bloqueado por padrão


class AIConfig(Base):
    """
    Configuração do assistente IA para um workspace.
    
    Cada workspace tem UMA configuração de IA que se aplica
    a todos os canais de atendimento.
    """
    __tablename__ = "ai_configs"
    
    id = Column(Integer, primary_key=True, index=True)
    
    # Relacionamento com workspace (1:1)
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=False, unique=True, index=True)
    
    # Status
    is_enabled = Column(Boolean, default=True)
    
    # Identidade do assistente
    assistant_name = Column(String(100), default="Assistente")
    tone_of_voice = Column(Enum(ToneOfVoice), default=ToneOfVoice.CORDIAL)
    
    # Prompt personalizado pelo cliente
    system_prompt = Column(Text)
    # Exemplo: "Você é assistente da Pousada Sol Nascente. Seja cordial..."
    
    # Informações do negócio (FAQ estático)
    business_info = Column(Text)
    # Exemplo: "Horário check-in: 14h. WiFi: senha 'sol2024'..."
    
    # Políticas de ação por tipo
    action_policies = Column(JSON, default=dict)
    # Exemplo: {
    #   "asaas_get_balance": "auto",
    #   "asaas_create_payment": "confirm",
    #   "asaas_cancel_payment": "blocked",
    #   "default_read": "auto",
    #   "default_create": "confirm",
    #   "default_modify": "confirm",
    #   "default_delete": "blocked"
    # }
    
    # Limites de segurança
    limits = Column(JSON, default=dict)
    # Exemplo: {
    #   "max_payment_amount": 1000.00,
    #   "daily_actions_limit": 50,
    #   "require_customer_match": true,
    #   "max_messages_per_conversation": 100
    # }
    
    # Configuração de fallback
    fallback_message = Column(Text, default="Vou verificar com a equipe e retorno em breve!")
    fallback_notify_email = Column(String(255))
    fallback_notify_whatsapp = Column(String(20))
    
    # Configuração de handoff para humano
    handoff_keywords = Column(JSON, default=list)  # ["falar com atendente", "humano"]
    handoff_message = Column(Text, default="Um momento, vou transferir para nossa equipe!")
    
    # Respostas automáticas especiais
    greeting_message = Column(Text)  # Primeira mensagem de uma conversa
    out_of_hours_message = Column(Text)  # Fora do horário de atendimento
    
    # Modelo de IA preferido
    preferred_model = Column(String(50), default="gpt-4")
    temperature = Column(Float, default=settings.DEFAULT_LLM_TEMPERATURE)
    max_tokens = Column(Integer, default=4000)
    
    # Idioma
    language = Column(String(10), default="pt-BR")
    
    # Estatísticas
    total_conversations = Column(Integer, default=0)
    total_messages_sent = Column(Integer, default=0)
    total_actions_executed = Column(Integer, default=0)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    workspace = relationship("Workspace", back_populates="ai_config", uselist=False)
    
    def __repr__(self):
        return f"<AIConfig(id={self.id}, workspace_id={self.workspace_id})>"
    
    def get_action_policy(self, action_name: str, action_category: ActionCategory) -> ActionPolicy:
        """
        Retorna a política para uma ação específica.
        
        Prioridade:
        1. Política específica para a ação
        2. Política padrão para a categoria
        3. Fallback seguro
        """
        policies = self.action_policies or {}
        
        # 1. Política específica
        if action_name in policies:
            return ActionPolicy(policies[action_name])
        
        # 2. Política padrão para categoria
        default_key = f"default_{action_category.value}"
        if default_key in policies:
            return ActionPolicy(policies[default_key])
        
        # 3. Fallback seguro por categoria
        category_defaults = {
            ActionCategory.READ: ActionPolicy.AUTO,
            ActionCategory.CREATE: ActionPolicy.CONFIRM,
            ActionCategory.MODIFY: ActionPolicy.CONFIRM,
            ActionCategory.DELETE: ActionPolicy.CONFIRM,   # V2: confirmação via side-effect guard; use BLOCKED explícito no workspace para bloquear
        }
        return category_defaults.get(action_category, ActionPolicy.CONFIRM)
    
    def get_limit(self, limit_name: str, default: any = None) -> any:
        """Retorna um limite específico"""
        limits = self.limits or {}
        return limits.get(limit_name, default)
    
    def build_system_prompt(self, contact_name: str = None, channel_type: str = None) -> str:
        """
        Monta o system prompt completo para o LLM.
        
        Combina:
        - Prompt personalizado do cliente
        - Informações do negócio
        - Instruções de segurança
        - Contexto da conversa
        """
        parts = []
        
        # Identidade
        parts.append(f"Você é {self.assistant_name}.")
        
        # Tom de voz
        tone_instructions = {
            ToneOfVoice.FORMAL: "Use linguagem formal e profissional.",
            ToneOfVoice.CORDIAL: "Seja cordial e amigável, mas profissional.",
            ToneOfVoice.CASUAL: "Seja descontraído e informal.",
            ToneOfVoice.PROFESSIONAL: "Mantenha tom executivo e direto.",
        }
        parts.append(tone_instructions.get(self.tone_of_voice, ""))
        
        # Prompt customizado
        if self.system_prompt:
            parts.append(f"\n## Instruções do Negócio\n{self.system_prompt}")
        
        # Informações do negócio
        if self.business_info:
            parts.append(f"\n## Informações Importantes\n{self.business_info}")
        
        # Instruções de segurança
        parts.append("""
## Regras de Segurança
- Para CONSULTAS (ver saldo, listar pagamentos): pode executar diretamente
- Para CRIAÇÕES (criar cobrança, agendar): peça confirmação antes
- Para ALTERAÇÕES (cancelar, remarcar): sempre peça confirmação
- Para EXCLUSÕES: informe que não é possível fazer isso automaticamente
- Se não souber a resposta, diga que vai verificar
- Nunca invente informações sobre pagamentos ou valores
""")
        
        # Contexto
        if contact_name:
            parts.append(f"\n## Contexto Atual\nVocê está conversando com: {contact_name}")
        if channel_type:
            parts.append(f"Canal: {channel_type}")
        
        # Idioma
        parts.append(f"\nResponda sempre em {self.language}.")
        
        return "\n".join(parts)

    def build_channel_overrides(
        self, contact_name: str = None, channel_type: str = None
    ) -> str:
        """
        Return tenant-specific overrides (identity, tone, business context).

        Used by the prompt builder to append tenant customizations on top of
        the base system prompt. Does NOT include security rules, agent catalog,
        or SOUL — those live in the base template.
        """
        parts = []

        # Assistant identity
        parts.append(f"## Configuração do Assistente")
        parts.append(f"Nome: {self.assistant_name}")

        # Tone of voice
        tone_instructions = {
            ToneOfVoice.FORMAL: "Use linguagem formal e profissional.",
            ToneOfVoice.CORDIAL: "Seja cordial e amigável, mas profissional.",
            ToneOfVoice.CASUAL: "Seja descontraído e informal.",
            ToneOfVoice.PROFESSIONAL: "Mantenha tom executivo e direto.",
        }
        tone = tone_instructions.get(self.tone_of_voice, "")
        if tone:
            parts.append(tone)

        # Tenant custom instructions
        if self.system_prompt:
            parts.append(f"\n## Instruções do Negócio\n{self.system_prompt}")

        # Business info
        if self.business_info:
            parts.append(
                f"\n## Informações Importantes\n{self.business_info}"
            )

        # Conversation context
        if contact_name:
            parts.append(
                f"\n## Contexto Atual\nConversando com: {contact_name}"
            )
        if channel_type:
            parts.append(f"Canal: {channel_type}")

        # Language
        if self.language:
            parts.append(f"\nResponda sempre em {self.language}.")

        return "\n".join(p for p in parts if p)


