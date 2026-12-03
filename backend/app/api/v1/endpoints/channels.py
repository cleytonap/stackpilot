"""
Channels API - Gerenciamento de canais de atendimento

Endpoints para:
- Listar canais do workspace
- Adicionar novo canal (WhatsApp, Instagram, etc.)
- Configurar canal existente
- Testar conexão
- Remover canal
"""

import secrets
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.deps import get_db, get_current_active_user
from app.core.encryption import encryption_service
from app.models.user import User
from app.models.channel import Channel, ChannelType, ChannelProvider, ChannelStatus
from app.models.ai_config import AIConfig, ToneOfVoice

router = APIRouter()


# Schemas
class ChannelCreate(BaseModel):
    """Schema para criar um novo canal"""
    name: str = Field(..., min_length=1, max_length=100, description="Nome do canal")
    channel_type: ChannelType = Field(..., description="Tipo do canal")
    provider: ChannelProvider = Field(..., description="Provedor do canal")
    identifier: Optional[str] = Field(None, description="Identificador (número, handle)")
    api_token: str = Field(..., min_length=1, description="Token de API do provedor")
    webhook_secret: Optional[str] = Field(None, description="Secret para validar webhooks")
    provider_config: Optional[dict] = Field(default_factory=dict, description="Configurações específicas do provedor")


class ChannelUpdate(BaseModel):
    """Schema para atualizar canal"""
    name: Optional[str] = Field(None, max_length=100)
    identifier: Optional[str] = None
    api_token: Optional[str] = None
    webhook_secret: Optional[str] = None
    provider_config: Optional[dict] = None
    status: Optional[ChannelStatus] = None
    is_active: Optional[bool] = None
    auto_reply_enabled: Optional[bool] = None
    operating_hours_enabled: Optional[bool] = None
    operating_hours: Optional[dict] = None
    out_of_hours_message: Optional[str] = None


class ChannelResponse(BaseModel):
    """Schema de resposta do canal"""
    id: int
    name: str
    channel_type: ChannelType
    provider: ChannelProvider
    identifier: Optional[str]
    status: ChannelStatus
    status_message: Optional[str]
    is_active: bool
    auto_reply_enabled: bool
    webhook_url: Optional[str]
    operating_hours_enabled: bool
    operating_hours: Optional[dict]
    
    class Config:
        from_attributes = True


class AIConfigCreate(BaseModel):
    """Schema para criar/atualizar configuração de IA"""
    assistant_name: str = Field(default="Assistente", max_length=100)
    tone_of_voice: ToneOfVoice = ToneOfVoice.CORDIAL
    system_prompt: Optional[str] = None
    business_info: Optional[str] = None
    action_policies: Optional[dict] = None
    limits: Optional[dict] = None
    fallback_message: Optional[str] = None
    fallback_notify_email: Optional[str] = None
    handoff_keywords: Optional[List[str]] = None
    handoff_message: Optional[str] = None
    greeting_message: Optional[str] = None
    out_of_hours_message: Optional[str] = None


class AIConfigResponse(BaseModel):
    """Schema de resposta da configuração de IA"""
    id: int
    workspace_id: int
    is_enabled: bool
    assistant_name: str
    tone_of_voice: ToneOfVoice
    system_prompt: Optional[str]
    business_info: Optional[str]
    action_policies: Optional[dict]
    limits: Optional[dict]
    fallback_message: Optional[str]
    handoff_keywords: Optional[List[str]]
    
    class Config:
        from_attributes = True


def get_user_workspace_id(user: User) -> int:
    """Obtém o workspace_id do usuário atual."""
    workspace = user.get_primary_workspace()
    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User has no workspace"
        )
    return workspace.id


def generate_webhook_url(channel_id: int) -> str:
    """Gera URL do webhook para o canal."""
    from app.core.config import settings
    base_url = getattr(settings, 'API_BASE_URL', 'https://api.stackpilot.com')
    return f"{base_url}/api/v1/webhooks/channel/{channel_id}"


# Endpoints de Canais

@router.get("/", response_model=List[ChannelResponse])
def list_channels(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Lista todos os canais do workspace do usuário."""
    workspace_id = get_user_workspace_id(current_user)
    
    channels = db.query(Channel).filter(
        Channel.workspace_id == workspace_id
    ).order_by(Channel.created_at.desc()).all()
    
    return channels


@router.post("/", response_model=ChannelResponse, status_code=status.HTTP_201_CREATED)
async def create_channel(
    channel_data: ChannelCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Cria um novo canal de atendimento.
    
    O cliente deve primeiro criar conta no provedor (360dialog, Twilio, etc.)
    e depois configurar o canal aqui com o token recebido.
    """
    workspace_id = get_user_workspace_id(current_user)
    
    # Verificar se já existe canal com mesmo identifier
    if channel_data.identifier:
        existing = db.query(Channel).filter(
            Channel.workspace_id == workspace_id,
            Channel.channel_type == channel_data.channel_type,
            Channel.identifier == channel_data.identifier
        ).first()
        
        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Channel with this identifier already exists"
            )
    
    # Criptografar token
    encrypted_token = encryption_service.encrypt(channel_data.api_token)
    
    # Criar canal
    channel = Channel(
        workspace_id=workspace_id,
        name=channel_data.name,
        channel_type=channel_data.channel_type,
        provider=channel_data.provider,
        identifier=channel_data.identifier,
        encrypted_token=encrypted_token,
        webhook_secret=channel_data.webhook_secret or secrets.token_hex(32),
        provider_config=channel_data.provider_config or {},
        status=ChannelStatus.PENDING,
        is_active=True,
        auto_reply_enabled=True
    )
    
    db.add(channel)
    db.flush()
    
    # Gerar URL do webhook
    channel.webhook_url = generate_webhook_url(channel.id)
    
    db.commit()
    db.refresh(channel)
    
    return channel


# Endpoints de Configuração de IA (MUST BE BEFORE /{channel_id} routes!)

@router.get("/ai-config", response_model=AIConfigResponse)
def get_ai_config(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Obtém configuração de IA do workspace."""
    workspace_id = get_user_workspace_id(current_user)
    
    ai_config = db.query(AIConfig).filter(
        AIConfig.workspace_id == workspace_id
    ).first()
    
    if not ai_config:
        # Criar configuração padrão
        ai_config = AIConfig(
            workspace_id=workspace_id,
            is_enabled=True,
            assistant_name="Assistente",
            tone_of_voice=ToneOfVoice.CORDIAL
        )
        db.add(ai_config)
        db.commit()
        db.refresh(ai_config)
    
    return ai_config


@router.put("/ai-config", response_model=AIConfigResponse)
def update_ai_config(
    config_data: AIConfigCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Atualiza configuração de IA do workspace."""
    workspace_id = get_user_workspace_id(current_user)
    
    ai_config = db.query(AIConfig).filter(
        AIConfig.workspace_id == workspace_id
    ).first()
    
    if not ai_config:
        ai_config = AIConfig(workspace_id=workspace_id)
        db.add(ai_config)
    
    # Atualizar campos
    update_data = config_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        if hasattr(ai_config, field):
            setattr(ai_config, field, value)
    
    db.commit()
    db.refresh(ai_config)
    
    return ai_config


@router.post("/ai-config/toggle")
def toggle_ai(
    enabled: bool,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Ativa ou desativa a IA do workspace."""
    workspace_id = get_user_workspace_id(current_user)
    
    ai_config = db.query(AIConfig).filter(
        AIConfig.workspace_id == workspace_id
    ).first()
    
    if not ai_config:
        ai_config = AIConfig(workspace_id=workspace_id, is_enabled=enabled)
        db.add(ai_config)
    else:
        ai_config.is_enabled = enabled
    
    db.commit()
    
    return {"enabled": enabled}


# Endpoints de Canais com {channel_id} parameter

@router.get("/{channel_id}", response_model=ChannelResponse)
def get_channel(
    channel_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Obtém detalhes de um canal específico."""
    workspace_id = get_user_workspace_id(current_user)
    
    channel = db.query(Channel).filter(
        Channel.id == channel_id,
        Channel.workspace_id == workspace_id
    ).first()
    
    if not channel:
        raise HTTPException(status_code=404, detail="Channel not found")
    
    return channel


@router.patch("/{channel_id}", response_model=ChannelResponse)
def update_channel(
    channel_id: int,
    channel_data: ChannelUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Atualiza configurações de um canal."""
    workspace_id = get_user_workspace_id(current_user)
    
    channel = db.query(Channel).filter(
        Channel.id == channel_id,
        Channel.workspace_id == workspace_id
    ).first()
    
    if not channel:
        raise HTTPException(status_code=404, detail="Channel not found")
    
    # Atualizar campos
    update_data = channel_data.model_dump(exclude_unset=True)
    
    # Criptografar token se foi enviado
    if "api_token" in update_data and update_data["api_token"]:
        update_data["encrypted_token"] = encryption_service.encrypt(update_data.pop("api_token"))
    elif "api_token" in update_data:
        del update_data["api_token"]
    
    for field, value in update_data.items():
        if hasattr(channel, field):
            setattr(channel, field, value)
    
    db.commit()
    db.refresh(channel)
    
    return channel


@router.delete("/{channel_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_channel(
    channel_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Remove um canal."""
    workspace_id = get_user_workspace_id(current_user)
    
    channel = db.query(Channel).filter(
        Channel.id == channel_id,
        Channel.workspace_id == workspace_id
    ).first()
    
    if not channel:
        raise HTTPException(status_code=404, detail="Channel not found")
    
    db.delete(channel)
    db.commit()
    
    return None


@router.post("/{channel_id}/test")
async def test_channel_connection(
    channel_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Testa a conexão com o provedor do canal.
    
    Verifica se as credenciais estão corretas.
    """
    workspace_id = get_user_workspace_id(current_user)
    
    channel = db.query(Channel).filter(
        Channel.id == channel_id,
        Channel.workspace_id == workspace_id
    ).first()
    
    if not channel:
        raise HTTPException(status_code=404, detail="Channel not found")
    
    # Criar adaptador e testar
    from app.api.v1.endpoints.webhooks import get_adapter_for_channel
    
    try:
        adapter = get_adapter_for_channel(channel)
        is_valid = await adapter.validate_credentials()
        
        if is_valid:
            channel.status = ChannelStatus.ACTIVE
            channel.status_message = "Conexão verificada com sucesso"
        else:
            channel.status = ChannelStatus.ERROR
            channel.status_message = "Credenciais inválidas"
        
        db.commit()
        
        return {
            "success": is_valid,
            "status": channel.status.value,
            "message": channel.status_message
        }
        
    except Exception as e:
        channel.status = ChannelStatus.ERROR
        channel.status_message = str(e)
        db.commit()
        
        return {
            "success": False,
            "status": "error",
            "message": str(e)
        }


@router.get("/{channel_id}/webhook-instructions")
def get_webhook_instructions(
    channel_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Retorna instruções para configurar o webhook no provedor.
    """
    workspace_id = get_user_workspace_id(current_user)
    
    channel = db.query(Channel).filter(
        Channel.id == channel_id,
        Channel.workspace_id == workspace_id
    ).first()
    
    if not channel:
        raise HTTPException(status_code=404, detail="Channel not found")
    
    from app.api.v1.endpoints.webhooks import get_adapter_for_channel
    
    try:
        adapter = get_adapter_for_channel(channel)
        instructions = adapter.get_webhook_url_instructions(channel.webhook_url)
        
        return {
            "webhook_url": channel.webhook_url,
            "instructions": instructions
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
