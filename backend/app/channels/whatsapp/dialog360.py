"""
360dialog WhatsApp Adapter

Implementação do adaptador para 360dialog, provedor recomendado para Brasil.
Documentação: https://docs.360dialog.com/
"""

import hmac
import hashlib
import httpx
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.channels.base import (
    BaseChannelAdapter,
    ChannelMessage,
    ChannelResponse,
    SendResult,
    ContentType
)


class Dialog360Adapter(BaseChannelAdapter):
    """
    Adaptador para 360dialog WhatsApp Business API.
    
    Configuração esperada:
    {
        "api_token": "seu_token_360dialog",
        "webhook_secret": "secret_para_validar_webhooks",
        "phone_number_id": "id_do_numero" (opcional)
    }
    """
    
    name = "whatsapp_360dialog"
    display_name = "WhatsApp (360dialog)"
    channel_type = "whatsapp"
    provider = "360dialog"
    
    API_BASE_URL = "https://waba.360dialog.io/v1"
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.phone_number_id = config.get("phone_number_id")
    
    def parse_webhook(self, payload: Dict[str, Any], headers: Dict[str, str]) -> List[ChannelMessage]:
        """
        Parseia webhook do 360dialog.
        
        Formato do payload:
        {
            "messages": [{
                "from": "5511999999999",
                "id": "wamid.xxx",
                "timestamp": "1234567890",
                "type": "text",
                "text": {"body": "Olá"}
            }],
            "contacts": [{
                "profile": {"name": "João"},
                "wa_id": "5511999999999"
            }]
        }
        """
        messages = []
        
        # Pegar mensagens do payload
        raw_messages = payload.get("messages", [])
        contacts = {c.get("wa_id"): c for c in payload.get("contacts", [])}
        
        for msg in raw_messages:
            # Ignorar status updates
            if "statuses" in payload and not raw_messages:
                continue
            
            sender_id = msg.get("from", "")
            contact_info = contacts.get(sender_id, {})
            profile = contact_info.get("profile", {})
            
            # Determinar tipo de conteúdo
            msg_type = msg.get("type", "text")
            content_type = self._map_content_type(msg_type)
            
            # Extrair conteúdo
            content = ""
            media_url = None
            media_mime_type = None
            
            if msg_type == "text":
                content = msg.get("text", {}).get("body", "")
            elif msg_type == "image":
                image_data = msg.get("image", {})
                content = image_data.get("caption", "")
                media_url = image_data.get("id")  # ID da mídia, precisa baixar
                media_mime_type = image_data.get("mime_type")
            elif msg_type == "audio":
                audio_data = msg.get("audio", {})
                media_url = audio_data.get("id")
                media_mime_type = audio_data.get("mime_type")
            elif msg_type == "document":
                doc_data = msg.get("document", {})
                content = doc_data.get("caption", doc_data.get("filename", ""))
                media_url = doc_data.get("id")
                media_mime_type = doc_data.get("mime_type")
            elif msg_type == "location":
                loc_data = msg.get("location", {})
                content = f"📍 Localização: {loc_data.get('latitude')}, {loc_data.get('longitude')}"
            elif msg_type == "interactive":
                # Resposta de botão ou lista
                interactive = msg.get("interactive", {})
                if interactive.get("type") == "button_reply":
                    content = interactive.get("button_reply", {}).get("title", "")
                elif interactive.get("type") == "list_reply":
                    content = interactive.get("list_reply", {}).get("title", "")
            
            # Criar mensagem normalizada
            channel_message = ChannelMessage(
                message_id=msg.get("id", ""),
                channel_identifier=sender_id,
                content_type=content_type,
                content=content,
                media_url=media_url,
                media_mime_type=media_mime_type,
                sender_name=profile.get("name"),
                reply_to_message_id=msg.get("context", {}).get("id"),
                is_forwarded=msg.get("context", {}).get("forwarded", False),
                raw_data=msg,
                timestamp=datetime.fromtimestamp(int(msg.get("timestamp", 0))) if msg.get("timestamp") else datetime.utcnow()
            )
            
            messages.append(channel_message)
        
        return messages
    
    def validate_webhook(self, payload: Dict[str, Any], headers: Dict[str, str]) -> bool:
        """
        Valida assinatura do webhook.
        
        360dialog usa X-Hub-Signature-256 para validação.
        """
        if not self.webhook_secret:
            return True  # Se não configurou secret, aceita tudo
        
        signature = headers.get("X-Hub-Signature-256", "")
        if not signature.startswith("sha256="):
            return False
        
        expected_signature = signature[7:]  # Remove "sha256="
        
        # Calcular HMAC
        import json
        payload_str = json.dumps(payload, separators=(',', ':'))
        calculated = hmac.new(
            self.webhook_secret.encode(),
            payload_str.encode(),
            hashlib.sha256
        ).hexdigest()
        
        return hmac.compare_digest(calculated, expected_signature)
    
    async def send_message(self, to: str, response: ChannelResponse) -> SendResult:
        """Envia mensagem via 360dialog API."""
        
        to_formatted = self.format_phone_number(to)
        
        # Construir payload baseado no tipo
        if response.content_type == ContentType.TEXT:
            payload = {
                "messaging_product": "whatsapp",
                "to": to_formatted,
                "type": "text",
                "text": {"body": response.content}
            }
        elif response.content_type == ContentType.IMAGE:
            payload = {
                "messaging_product": "whatsapp",
                "to": to_formatted,
                "type": "image",
                "image": {
                    "link": response.media_url,
                    "caption": response.media_caption or ""
                }
            }
        elif response.buttons:
            # Mensagem interativa com botões
            buttons = [
                {"type": "reply", "reply": {"id": b["id"], "title": b["title"]}}
                for b in response.buttons[:3]  # Máximo 3 botões
            ]
            payload = {
                "messaging_product": "whatsapp",
                "to": to_formatted,
                "type": "interactive",
                "interactive": {
                    "type": "button",
                    "body": {"text": response.content},
                    "action": {"buttons": buttons}
                }
            }
        else:
            payload = {
                "messaging_product": "whatsapp",
                "to": to_formatted,
                "type": "text",
                "text": {"body": response.content}
            }
        
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{self.API_BASE_URL}/messages",
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {self.api_token}",
                        "Content-Type": "application/json"
                    },
                    timeout=30.0
                )
                
                if resp.status_code in [200, 201]:
                    data = resp.json()
                    return SendResult(
                        success=True,
                        message_id=data.get("messages", [{}])[0].get("id"),
                        raw_response=data
                    )
                else:
                    return SendResult(
                        success=False,
                        error=f"API error: {resp.status_code} - {resp.text}",
                        raw_response=resp.json() if resp.text else None
                    )
        except Exception as e:
            return SendResult(success=False, error=str(e))
    
    async def send_typing_indicator(self, to: str, message_id: str | None = None) -> bool:
        """Envia indicador de digitação (não suportado nativamente pelo 360dialog)."""
        # 360dialog não suporta typing — retorna False para que o
        # conversation_manager faça mark_as_read separadamente
        return False
    
    async def mark_as_read(self, message_id: str) -> bool:
        """Marca mensagem como lida."""
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{self.API_BASE_URL}/messages",
                    json={
                        "messaging_product": "whatsapp",
                        "status": "read",
                        "message_id": message_id
                    },
                    headers={
                        "Authorization": f"Bearer {self.api_token}",
                        "Content-Type": "application/json"
                    },
                    timeout=10.0
                )
                return resp.status_code in [200, 201]
        except Exception:
            return False
    
    async def validate_credentials(self) -> bool:
        """Valida credenciais fazendo chamada de teste."""
        try:
            async with httpx.AsyncClient() as client:
                # Endpoint de health check do 360dialog
                resp = await client.get(
                    f"{self.API_BASE_URL}/configs/webhook",
                    headers={"Authorization": f"Bearer {self.api_token}"},
                    timeout=10.0
                )
                return resp.status_code == 200
        except Exception:
            return False
    
    def get_webhook_url_instructions(self, webhook_url: str) -> str:
        """Instruções para configurar webhook no 360dialog."""
        return f"""
## Configuração do Webhook no 360dialog

1. Acesse o painel do 360dialog: https://hub.360dialog.com
2. Vá em **Settings** → **Webhooks**
3. Configure:
   - **Webhook URL**: `{webhook_url}`
   - **Webhook Events**: Marque `messages` e `message_status`
4. Salve as configurações

O webhook começará a receber mensagens automaticamente.
"""
    
    def _map_content_type(self, msg_type: str) -> ContentType:
        """Mapeia tipo de mensagem do WhatsApp para ContentType."""
        mapping = {
            "text": ContentType.TEXT,
            "image": ContentType.IMAGE,
            "audio": ContentType.AUDIO,
            "video": ContentType.VIDEO,
            "document": ContentType.DOCUMENT,
            "location": ContentType.LOCATION,
            "contacts": ContentType.CONTACT,
            "sticker": ContentType.STICKER,
            "interactive": ContentType.INTERACTIVE,
        }
        return mapping.get(msg_type, ContentType.TEXT)
