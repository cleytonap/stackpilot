"""
Base Channel Adapter - Interface abstrata para todos os canais de atendimento

Cada canal (WhatsApp, Instagram, Telegram, etc.) implementa esta interface,
permitindo que o sistema processe mensagens de forma unificada.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional
from enum import Enum


class ContentType(str, Enum):
    """Tipos de conteúdo suportados"""
    TEXT = "text"
    IMAGE = "image"
    AUDIO = "audio"
    VIDEO = "video"
    DOCUMENT = "document"
    LOCATION = "location"
    CONTACT = "contact"
    STICKER = "sticker"
    INTERACTIVE = "interactive"  # Botões, listas


@dataclass
class ChannelMessage:
    """
    Mensagem normalizada recebida de qualquer canal.
    
    Todos os adaptadores convertem mensagens do provedor
    para este formato unificado.
    """
    # Identificação
    message_id: str                    # ID da mensagem no provedor
    channel_identifier: str            # Número/ID do remetente
    
    # Conteúdo
    content_type: ContentType = ContentType.TEXT
    content: str = ""                  # Texto ou caption
    media_url: Optional[str] = None    # URL da mídia (se aplicável)
    media_mime_type: Optional[str] = None
    
    # Metadados do remetente
    sender_name: Optional[str] = None
    sender_profile_picture: Optional[str] = None
    
    # Contexto
    reply_to_message_id: Optional[str] = None  # Se é resposta a outra mensagem
    is_forwarded: bool = False
    
    # Dados brutos do provedor
    raw_data: Dict[str, Any] = field(default_factory=dict)
    
    # Timestamp
    timestamp: datetime = field(default_factory=datetime.utcnow)
    
    def is_text(self) -> bool:
        return self.content_type == ContentType.TEXT
    
    def is_media(self) -> bool:
        return self.content_type in [ContentType.IMAGE, ContentType.AUDIO, ContentType.VIDEO, ContentType.DOCUMENT]


@dataclass
class ChannelResponse:
    """
    Resposta a ser enviada para o canal.
    """
    # Conteúdo
    content_type: ContentType = ContentType.TEXT
    content: str = ""
    media_url: Optional[str] = None
    media_caption: Optional[str] = None
    
    # Interatividade (botões, quick replies)
    buttons: Optional[List[Dict[str, str]]] = None
    # Exemplo: [{"id": "sim", "title": "Sim"}, {"id": "nao", "title": "Não"}]

    # WhatsApp Flows (Meta Cloud API)
    flow_data: Optional[Dict[str, Any]] = None
    # Exemplo: {"flow_id": "123", "flow_cta": "Abrir formulário",
    #           "screen": "ONBOARDING_SCREEN", "data": {}}
    
    # Metadados
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SendResult:
    """Resultado do envio de mensagem"""
    success: bool
    message_id: Optional[str] = None  # ID da mensagem no provedor
    error: Optional[str] = None
    raw_response: Optional[Dict[str, Any]] = None


class BaseChannelAdapter(ABC):
    """
    Classe base abstrata para adaptadores de canal.
    
    Cada provedor (360dialog, Twilio, Meta Cloud API, etc.)
    implementa esta interface.
    """
    
    # Metadados do adaptador
    name: str = ""                    # Ex: "whatsapp_360dialog"
    display_name: str = ""            # Ex: "WhatsApp (360dialog)"
    channel_type: str = ""            # Ex: "whatsapp"
    provider: str = ""                # Ex: "360dialog"
    
    def __init__(self, config: Dict[str, Any]):
        """
        Inicializa o adaptador com configuração.
        
        Args:
            config: Configuração do canal incluindo token, etc.
        """
        self.config = config
        self.api_token = config.get("api_token", "")
        self.webhook_secret = config.get("webhook_secret", "")
    
    @abstractmethod
    def parse_webhook(self, payload: Dict[str, Any], headers: Dict[str, str]) -> List[ChannelMessage]:
        """
        Parseia payload do webhook e retorna mensagens normalizadas.
        
        Args:
            payload: Body do webhook recebido
            headers: Headers da requisição
            
        Returns:
            Lista de mensagens normalizadas
        """
        pass
    
    @abstractmethod
    def validate_webhook(self, payload: Dict[str, Any], headers: Dict[str, str]) -> bool:
        """
        Valida assinatura/autenticidade do webhook.
        
        Args:
            payload: Body do webhook
            headers: Headers da requisição
            
        Returns:
            True se webhook é válido
        """
        pass
    
    @abstractmethod
    async def send_message(
        self,
        to: str,
        response: ChannelResponse
    ) -> SendResult:
        """
        Envia mensagem para o canal.
        
        Args:
            to: Identificador do destinatário (número, user_id, etc.)
            response: Resposta a enviar
            
        Returns:
            Resultado do envio
        """
        pass
    
    @abstractmethod
    async def send_typing_indicator(self, to: str, message_id: str | None = None) -> bool:
        """
        Envia indicador de digitação.
        
        Args:
            to: Identificador do destinatário
            message_id: ID da mensagem (necessário para Meta Cloud API)
            
        Returns:
            True se enviado com sucesso
        """
        pass
    
    @abstractmethod
    async def mark_as_read(self, message_id: str) -> bool:
        """
        Marca mensagem como lida.
        
        Args:
            message_id: ID da mensagem no provedor
            
        Returns:
            True se marcado com sucesso
        """
        pass
    
    async def download_media(self, media_id: str) -> tuple:
        """
        Baixa mídia pelo ID do provedor.

        Args:
            media_id: ID da mídia no provedor

        Returns:
            Tuple[bytes, str]: (conteúdo_binário, mime_type)
        """
        raise NotImplementedError(
            f"{self.__class__.__name__} does not support media download"
        )

    async def send_reaction(self, to: str, message_id: str, emoji: str) -> bool:
        """
        Envia emoji reaction a uma mensagem.
        Default: não suportado (retorna False).
        
        Args:
            to: Identificador do destinatário
            message_id: ID da mensagem
            emoji: Emoji para reagir
            
        Returns:
            True se enviado com sucesso
        """
        return False
    
    @abstractmethod
    async def validate_credentials(self) -> bool:
        """
        Valida se as credenciais estão corretas.
        
        Geralmente faz uma chamada de teste à API.
        
        Returns:
            True se credenciais válidas
        """
        pass
    
    @abstractmethod
    def get_webhook_url_instructions(self, webhook_url: str) -> str:
        """
        Retorna instruções para configurar webhook no provedor.
        
        Args:
            webhook_url: URL do webhook gerada pelo sistema
            
        Returns:
            Texto com instruções para o usuário
        """
        pass
    
    def format_phone_number(self, phone: str) -> str:
        """
        Formata número de telefone para o padrão do provedor.
        
        Args:
            phone: Número em qualquer formato
            
        Returns:
            Número formatado
        """
        # Remove caracteres não numéricos
        digits = ''.join(filter(str.isdigit, phone))
        
        # Adiciona código do país se não tiver
        if len(digits) <= 11:  # Número brasileiro sem código
            digits = "55" + digits
        
        return digits
    
    def __repr__(self):
        return f"<{self.__class__.__name__}(name='{self.name}')>"
