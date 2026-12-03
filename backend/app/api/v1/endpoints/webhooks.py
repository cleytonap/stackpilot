"""
Webhook Endpoints - Recebe mensagens dos canais de atendimento

Este módulo recebe webhooks de provedores (360dialog, Twilio, Meta) e
roteia para o ConversationManager processar.
"""

import logging
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request, Response, BackgroundTasks
from sqlalchemy.orm import Session

from app.core.deps import get_db
from app.core.encryption import encryption_service
from app.core.config import settings
from app.db.session import SessionLocal
from app.models.channel import Channel, ChannelStatus, ChannelProvider
from app.channels.conversation_manager import ConversationManager
from app.channels.base import ContentType
from app.channels.whatsapp.dialog360 import Dialog360Adapter
from app.channels.whatsapp.twilio_adapter import TwilioWhatsAppAdapter
from app.channels.whatsapp.meta_cloud import MetaCloudAPIAdapter

logger = logging.getLogger(__name__)

router = APIRouter()


def get_adapter_for_channel(channel: Channel):
    """Factory para criar o adaptador correto baseado no provedor."""
    
    # Descriptografar token
    api_token = encryption_service.decrypt(channel.encrypted_token)
    
    config = {
        "api_token": api_token,
        "webhook_secret": channel.webhook_secret,
        **(channel.provider_config or {})
    }
    
    provider_adapters = {
        ChannelProvider.WHATSAPP_360DIALOG: Dialog360Adapter,
        ChannelProvider.WHATSAPP_TWILIO: TwilioWhatsAppAdapter,
        ChannelProvider.WHATSAPP_META_CLOUD: MetaCloudAPIAdapter,
    }
    
    adapter_class = provider_adapters.get(channel.provider)
    if not adapter_class:
        raise ValueError(f"No adapter for provider: {channel.provider}")
    
    return adapter_class(config)


async def _transcribe_audio_message(adapter, message):
    """
    Transcreve áudio do WhatsApp e atualiza message.content.

    Pipeline:
    1. Baixa o áudio via adapter.download_media(media_id)
    2. Transcreve com AudioTranscriber (OpenAI Whisper)
    3. Atualiza message.content com o texto transcrito

    Se falhar, retorna uma ChannelResponse com mensagem amigável
    para o usuário (em vez de deixar o áudio ser ignorado).
    """
    from app.services.audio_transcriber import AudioTranscriber, AudioTranscriptionError
    from app.channels.base import ChannelResponse

    try:
        # Baixar áudio do WhatsApp
        audio_bytes, mime_type = await adapter.download_media(message.media_url)

        # Transcrever
        transcriber = AudioTranscriber()
        try:
            result = await transcriber.transcribe(audio_bytes, mime_type)
        finally:
            await transcriber.aclose()

        # Atualizar conteúdo da mensagem com o texto transcrito
        message.content = f"[Áudio transcrito]: {result.text}"
        logger.info(
            f"[Webhook] Audio transcribed: {result.duration_seconds or '?'}s → "
            f"{len(result.text)} chars"
        )
        return None  # Sucesso — continuar pipeline normal

    except AudioTranscriptionError as e:
        logger.warning(f"[Webhook] Audio transcription error: {e}")
        return ChannelResponse(
            content=(
                "Não consegui entender o áudio 😕\n"
                "Pode tentar enviar novamente ou digitar sua mensagem?"
            )
        )
    except NotImplementedError:
        logger.warning(
            f"[Webhook] Adapter {adapter.__class__.__name__} does not support media download"
        )
        return ChannelResponse(
            content="Desculpe, ainda não consigo processar áudios por este canal."
        )
    except Exception as e:
        logger.exception(f"[Webhook] Unexpected error transcribing audio: {e}")
        return ChannelResponse(
            content=(
                "Tive um problema ao processar seu áudio.\n"
                "Pode tentar digitar sua mensagem?"
            )
        )


async def process_webhook_message(
    channel_id: int,
    payload: Dict[str, Any],
    headers: Dict[str, str],
):
    """
    Processa mensagem do webhook em background.

    Cria sua própria sessão de DB — background tasks NÃO devem compartilhar
    a sessão do request (o cleanup do get_db() pode fechar a sessão antes do
    commit, causando rollback silencioso dos dados flushed durante a task).
    """
    db = SessionLocal()
    try:
        # Obter canal
        channel = db.query(Channel).filter(Channel.id == channel_id).first()
        if not channel:
            logger.error(f"Channel {channel_id} not found")
            return
        
        # Criar adaptador
        adapter = get_adapter_for_channel(channel)
        
        # Parsear mensagens
        messages = adapter.parse_webhook(payload, headers)
        
        if not messages:
            logger.info(f"No messages in webhook for channel {channel_id}")
            return
        
        # Processar cada mensagem
        # Owner channel → OwnerBotHandler (usa credenciais do SME owner via contact.user_id)
        # B2B channel   → ConversationManager (usa credenciais do workspace owner)
        if channel.is_owner_channel:
            from app.channels.owner.owner_handler import OwnerBotHandler
            handler = OwnerBotHandler(db)
        else:
            handler = ConversationManager(db)

        for message in messages:
            logger.info(f"Processing message {message.message_id} from {message.channel_identifier}")

            # --- Audio transcription: transcrever ANTES de passar ao handler ---
            if message.content_type == ContentType.AUDIO and message.media_url:
                error_response = await _transcribe_audio_message(adapter, message)
                if error_response:
                    # Transcrição falhou — enviar mensagem de erro e pular
                    await adapter.send_message(
                        to=message.channel_identifier,
                        response=error_response,
                    )
                    continue

            # Processar e obter resposta
            if channel.is_owner_channel:
                response = await handler.process_message(
                    channel=channel,
                    adapter=adapter,
                    message=message
                )
            else:
                response = await handler.process_inbound_message(
                    channel=channel,
                    adapter=adapter,
                    message=message
                )

            # Enviar resposta se houver
            if response and response.content:
                result = await adapter.send_message(
                    to=message.channel_identifier,
                    response=response
                )

                if not result.success:
                    logger.error(f"Failed to send response: {result.error}")
                elif response.metadata.get("send_reaction"):
                    # Reação 👀 apenas para respostas da IA (não onboarding)
                    # Enviada APÓS a resposta para não limpar o typing indicator
                    try:
                        await adapter.send_reaction(
                            message.channel_identifier, message.message_id, "👀"
                        )
                    except Exception:
                        pass
        
        db.commit()
        
    except Exception as e:
        logger.exception(f"Error processing webhook: {e}")
        db.rollback()
    finally:
        db.close()


@router.post("/channel/{channel_id}")
async def receive_channel_webhook(
    channel_id: int,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Endpoint genérico para receber webhooks de qualquer canal.
    
    URL: POST /api/v1/webhooks/channel/{channel_id}
    
    O channel_id é usado para identificar qual canal está recebendo
    a mensagem e qual adaptador usar.
    """
    # Obter canal
    channel = db.query(Channel).filter(Channel.id == channel_id).first()
    if not channel:
        raise HTTPException(status_code=404, detail="Channel not found")
    
    if channel.status == ChannelStatus.DISCONNECTED:
        raise HTTPException(status_code=400, detail="Channel is disconnected")
    
    # Obter payload e headers
    try:
        # Tentar JSON primeiro
        payload = await request.json()
    except Exception:
        # Fallback para form data (Twilio usa form)
        form = await request.form()
        payload = dict(form)
    
    headers = dict(request.headers)
    
    # Criar adaptador para validar webhook
    try:
        adapter = get_adapter_for_channel(channel)
        
        # Validar assinatura do webhook
        if not adapter.validate_webhook(payload, headers):
            logger.warning(f"Invalid webhook signature for channel {channel_id}")
            raise HTTPException(status_code=401, detail="Invalid webhook signature")
        
    except ValueError as e:
        logger.error(f"Error creating adapter: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    
    # Processar em background para responder rápido ao provedor
    background_tasks.add_task(
        process_webhook_message,
        channel_id=channel_id,
        payload=payload,
        headers=headers,
    )

    # Responder OK imediatamente
    return {"status": "received"}


@router.get("/channel/{channel_id}")
async def verify_webhook(
    channel_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Endpoint de verificação de webhook (usado pelo Meta).
    
    Meta Cloud API envia GET com:
    - hub.mode=subscribe
    - hub.verify_token=<token>
    - hub.challenge=<challenge>
    
    Devemos retornar o challenge se o token estiver correto.
    """
    channel = db.query(Channel).filter(Channel.id == channel_id).first()
    if not channel:
        raise HTTPException(status_code=404, detail="Channel not found")
    
    # Parâmetros do Meta
    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")
    
    if mode == "subscribe":
        # Verificar token
        provider_config = channel.provider_config or {}
        expected_token = provider_config.get("webhook_verify_token", "")
        
        if token == expected_token:
            logger.info(f"Webhook verified for channel {channel_id}")
            return Response(content=challenge, media_type="text/plain")
        else:
            logger.warning(f"Invalid verify token for channel {channel_id}")
            raise HTTPException(status_code=403, detail="Invalid verify token")
    
    raise HTTPException(status_code=400, detail="Invalid request")


@router.post("/whatsapp/360dialog")
async def receive_360dialog_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Endpoint alternativo específico para 360dialog.
    
    Útil quando o cliente não quer configurar channel_id no webhook URL.
    Identifica o canal pelo número de telefone no payload.
    """
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")
    
    # Extrair phone_number_id do payload
    # 360dialog inclui metadata com o número
    metadata = payload.get("metadata", {})
    phone_number_id = metadata.get("phone_number_id")
    
    if not phone_number_id:
        # Tentar extrair do campo "to" nas mensagens
        messages = payload.get("messages", [])
        if messages:
            phone_number_id = messages[0].get("to")
    
    if not phone_number_id:
        raise HTTPException(status_code=400, detail="Could not identify channel")
    
    # Buscar canal pelo phone_number_id
    channel = db.query(Channel).filter(
        Channel.provider == ChannelProvider.WHATSAPP_360DIALOG,
        Channel.provider_config.contains({"phone_number_id": phone_number_id})
    ).first()
    
    if not channel:
        # Tentar buscar pelo identifier
        channel = db.query(Channel).filter(
            Channel.provider == ChannelProvider.WHATSAPP_360DIALOG,
            Channel.identifier == phone_number_id
        ).first()
    
    if not channel:
        raise HTTPException(status_code=404, detail="Channel not found for this number")
    
    headers = dict(request.headers)
    
    # Processar em background
    background_tasks.add_task(
        process_webhook_message,
        channel_id=channel.id,
        payload=payload,
        headers=headers,
    )

    return {"status": "received"}
