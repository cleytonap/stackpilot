"""
Meta Cloud API WhatsApp Adapter

Implementação do adaptador para Meta Cloud API (direto, sem intermediário).
Documentação: https://developers.facebook.com/docs/whatsapp/cloud-api
"""

import asyncio
import hmac
import hashlib
import logging
import httpx
from datetime import datetime
from typing import Any, Dict, List

logger = logging.getLogger(__name__)

from app.channels.base import (
    BaseChannelAdapter,
    ChannelMessage,
    ChannelResponse,
    SendResult,
    ContentType
)
from app.channels.whatsapp.whatsapp_formatter import markdown_to_whatsapp, split_message

class MetaCloudAPIAdapter(BaseChannelAdapter):
    """
    Adaptador para Meta Cloud API (WhatsApp Business Platform).
    
    Configuração esperada:
    {
        "api_token": "token_permanente_meta",
        "phone_number_id": "id_do_numero",
        "webhook_verify_token": "token_verificacao",
        "app_secret": "secret_do_app"
    }
    """
    
    name = "whatsapp_meta_cloud"
    display_name = "WhatsApp (Meta Cloud API)"
    channel_type = "whatsapp"
    provider = "meta_cloud"
    
    API_BASE_URL = "https://graph.facebook.com/v23.0"
    MAX_MSG_LENGTH = 4096

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.phone_number_id = config.get("phone_number_id", "")
        self.app_secret = config.get("app_secret", "")
        self.verify_token = config.get("webhook_verify_token", "")
        self._http_client: httpx.AsyncClient | None = None
    
    async def _get_client(self) -> httpx.AsyncClient:
        """Retorna httpx client reusável com connection pooling."""
        if self._http_client is None or self._http_client.is_closed:
            self._http_client = httpx.AsyncClient(
                base_url=f"{self.API_BASE_URL}/{self.phone_number_id}",
                headers={
                    "Authorization": f"Bearer {self.api_token}",
                    "Content-Type": "application/json",
                },
                timeout=30.0,
            )
        return self._http_client
    
    def parse_webhook(self, payload: Dict[str, Any], headers: Dict[str, str]) -> List[ChannelMessage]:
        """
        Parseia webhook da Meta Cloud API.
        
        Formato: https://developers.facebook.com/docs/whatsapp/cloud-api/webhooks/components
        """
        messages = []
        
        # Navegar estrutura do webhook
        entry = payload.get("entry", [])
        for e in entry:
            changes = e.get("changes", [])
            for change in changes:
                value = change.get("value", {})
                
                # Pegar contatos
                contacts = {c.get("wa_id"): c for c in value.get("contacts", [])}
                
                # Processar mensagens
                for msg in value.get("messages", []):
                    sender_id = msg.get("from", "")
                    contact_info = contacts.get(sender_id, {})
                    profile = contact_info.get("profile", {})
                    
                    # Tipo de mensagem
                    msg_type = msg.get("type", "text")
                    content_type = self._map_content_type(msg_type)
                    
                    # Extrair conteúdo
                    content = ""
                    media_url = None
                    media_mime_type = None
                    
                    if msg_type == "text":
                        content = msg.get("text", {}).get("body", "")
                    elif msg_type == "image":
                        img = msg.get("image", {})
                        content = img.get("caption", "")
                        media_url = img.get("id")
                        media_mime_type = img.get("mime_type")
                    elif msg_type == "audio":
                        audio = msg.get("audio", {})
                        media_url = audio.get("id")
                        media_mime_type = audio.get("mime_type")
                    elif msg_type == "document":
                        doc = msg.get("document", {})
                        content = doc.get("caption", doc.get("filename", ""))
                        media_url = doc.get("id")
                        media_mime_type = doc.get("mime_type")
                    elif msg_type == "interactive":
                        interactive = msg.get("interactive", {})
                        if interactive.get("type") == "button_reply":
                            content = interactive.get("button_reply", {}).get("title", "")
                        elif interactive.get("type") == "list_reply":
                            content = interactive.get("list_reply", {}).get("title", "")
                        elif interactive.get("type") == "nfm_reply":
                            # WhatsApp Flows response
                            nfm = interactive.get("nfm_reply", {})
                            import json as json_mod
                            try:
                                response_json = json_mod.loads(nfm.get("response_json", "{}"))
                            except (json_mod.JSONDecodeError, TypeError):
                                response_json = {}
                            content = nfm.get("body", "")
                            content_type = ContentType.INTERACTIVE
                    
                    # Build raw_data — enrich with parsed flow response if present
                    raw = dict(msg)
                    if msg_type == "interactive" and interactive.get("type") == "nfm_reply":
                        raw["flow_response"] = response_json

                    message = ChannelMessage(
                        message_id=msg.get("id", ""),
                        channel_identifier=sender_id,
                        content_type=content_type,
                        content=content,
                        media_url=media_url,
                        media_mime_type=media_mime_type,
                        sender_name=profile.get("name"),
                        reply_to_message_id=msg.get("context", {}).get("id"),
                        raw_data=raw,
                        timestamp=datetime.fromtimestamp(int(msg.get("timestamp", 0))) if msg.get("timestamp") else datetime.utcnow()
                    )
                    messages.append(message)
        
        return messages
    
    def validate_webhook(self, payload: Dict[str, Any], headers: Dict[str, str]) -> bool:
        """Valida assinatura do webhook usando app secret."""
        if not self.app_secret:
            return True
        
        signature = headers.get("X-Hub-Signature-256", "")
        if not signature.startswith("sha256="):
            return False
        
        expected = signature[7:]
        
        import json
        payload_str = json.dumps(payload, separators=(',', ':'))
        calculated = hmac.HMAC(
            self.app_secret.encode(),
            payload_str.encode(),
            hashlib.sha256
        ).hexdigest()
        
        return hmac.compare_digest(calculated, expected)
    
    async def send_message(self, to: str, response: ChannelResponse) -> SendResult:
        """Envia mensagem via Meta Cloud API com formatação e splitting."""
        
        to_formatted = self.format_phone_number(to)
        content = response.content
        
        # WhatsApp Flow message — payload completamente diferente
        if response.flow_data:
            payload = self._build_flow_payload(to_formatted, content, response.flow_data)
            return await self._send_payload(payload)
        
        # Aplicar formatação WhatsApp se for texto
        if response.content_type == ContentType.TEXT and not response.buttons:
            content = markdown_to_whatsapp(content)
        
        # Splitting de mensagens longas
        if len(content) > self.MAX_MSG_LENGTH and not response.buttons:
            return await self._send_long_message(to_formatted, content)
        
        payload = self._build_message_payload(to_formatted, content, response)
        return await self._send_payload(payload)
    
    async def _send_long_message(self, to: str, content: str) -> SendResult:
        """Envia mensagem longa dividida em chunks com pausa natural."""
        chunks = split_message(content, self.MAX_MSG_LENGTH)
        last_result = SendResult(success=False, error="No chunks")
        
        for i, chunk in enumerate(chunks):
            payload = {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": to,
                "type": "text",
                "text": {"body": chunk}
            }
            last_result = await self._send_payload(payload)
            if not last_result.success:
                return last_result
            if i < len(chunks) - 1:
                await asyncio.sleep(1)  # pausa natural entre chunks
        
        return last_result
    
    def _build_message_payload(self, to: str, content: str, response: ChannelResponse) -> dict:
        """Constrói payload da mensagem."""
        if response.buttons:
            buttons = [
                {"type": "reply", "reply": {"id": b["id"], "title": b["title"]}}
                for b in response.buttons[:3]
            ]
            return {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": to,
                "type": "interactive",
                "interactive": {
                    "type": "button",
                    "body": {"text": content},
                    "action": {"buttons": buttons}
                }
            }
        return {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to,
            "type": "text",
            "text": {"preview_url": True, "body": content}
        }

    def _build_flow_payload(self, to: str, body_text: str, flow_data: dict) -> dict:
        """Constrói payload de mensagem interativa tipo WhatsApp Flow.

        flow_data keys:
            flow_id (str): ID do Flow publicado na Meta
            flow_cta (str): Texto do botão CTA (máx. 20 chars)
            screen (str, optional): Tela inicial (default: ONBOARDING_SCREEN)
            data (dict, optional): Dados iniciais para a tela
            header (str, optional): Texto do header
            footer (str, optional): Texto do footer
            flow_token (str, optional): Token para identificar a sessão
        """
        action_payload = {
            "screen": flow_data.get("screen", "ONBOARDING_SCREEN"),
        }
        data = flow_data.get("data")
        if data:
            action_payload["data"] = data

        interactive = {
            "type": "flow",
            "body": {"text": body_text},
            "action": {
                "name": "flow",
                "parameters": {
                    "flow_message_version": "3",
                    "flow_id": flow_data["flow_id"],
                    "flow_cta": flow_data.get("flow_cta", "Abrir"),
                    "flow_action": "navigate",
                    "flow_action_payload": action_payload,
                },
            },
        }

        # Header e footer opcionais
        if flow_data.get("header"):
            interactive["header"] = {"type": "text", "text": flow_data["header"]}
        if flow_data.get("footer"):
            interactive["footer"] = {"text": flow_data["footer"]}
        # flow_token para identificar a sessão no response
        if flow_data.get("flow_token"):
            interactive["action"]["parameters"]["flow_token"] = flow_data["flow_token"]

        return {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to,
            "type": "interactive",
            "interactive": interactive,
        }
    
    async def _send_payload(self, payload: dict) -> SendResult:
        """Envia payload genérico para a API."""
        try:
            client = await self._get_client()
            resp = await client.post("/messages", json=payload)
            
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
                    error=f"API error: {resp.status_code} - {resp.text}"
                )
        except Exception as e:
            return SendResult(success=False, error=str(e))
    
    async def send_reaction(self, to: str, message_id: str, emoji: str) -> bool:
        """Envia emoji reaction a uma mensagem."""
        to_formatted = self.format_phone_number(to)
        try:
            client = await self._get_client()
            resp = await client.post(
                "/messages",
                json={
                    "messaging_product": "whatsapp",
                    "recipient_type": "individual",
                    "to": to_formatted,
                    "type": "reaction",
                    "reaction": {
                        "message_id": message_id,
                        "emoji": emoji
                    }
                }
            )
            success = resp.status_code in [200, 201]
            if success:
                logger.info(f"[MetaCloud] Reaction {emoji} sent for {message_id}")
            else:
                logger.warning(f"[MetaCloud] Reaction failed: {resp.status_code} - {resp.text}")
            return success
        except Exception as e:
            logger.warning(f"[MetaCloud] Reaction exception: {e}")
            return False
    
    async def send_typing_indicator(self, to: str, message_id: str | None = None) -> bool:
        """Envia indicador de digitação via Meta Cloud API.
        
        Na Meta Cloud API v23+, o typing indicator é enviado junto com
        mark_as_read. Este método faz a chamada combinada.
        
        Docs: https://developers.facebook.com/docs/whatsapp/cloud-api/guides/send-messages
        """
        if not message_id:
            logger.warning("[MetaCloud] Typing indicator requires message_id, skipping")
            return False

        try:
            client = await self._get_client()
            resp = await client.post(
                "/messages",
                json={
                    "messaging_product": "whatsapp",
                    "status": "read",
                    "message_id": message_id,
                    "typing_indicator": {
                        "type": "text"
                    }
                },
            )
            success = resp.status_code in [200, 201]
            if success:
                logger.info(f"[MetaCloud] Typing indicator + read receipt sent for {message_id}")
            else:
                logger.warning(f"[MetaCloud] Typing indicator failed: {resp.status_code} - {resp.text}")
            return success
        except Exception as e:
            logger.warning(f"[MetaCloud] Typing indicator exception: {e}")
            return False

    async def mark_as_read(self, message_id: str) -> bool:
        """Marca mensagem como lida (sem typing indicator)."""
        try:
            client = await self._get_client()
            resp = await client.post(
                "/messages",
                json={
                    "messaging_product": "whatsapp",
                    "status": "read",
                    "message_id": message_id
                },
            )
            success = resp.status_code in [200, 201]
            if success:
                logger.info(f"[MetaCloud] Message {message_id} marked as read")
            else:
                logger.warning(f"[MetaCloud] mark_as_read failed: {resp.status_code} - {resp.text}")
            return success
        except Exception as e:
            logger.warning(f"[MetaCloud] mark_as_read exception: {e}")
            return False
    
    async def validate_credentials(self) -> bool:
        """Valida credenciais."""
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"{self.API_BASE_URL}/{self.phone_number_id}",
                    headers={"Authorization": f"Bearer {self.api_token}"},
                    timeout=10.0
                )
                return resp.status_code == 200
        except Exception:
            return False
    
    def get_webhook_url_instructions(self, webhook_url: str) -> str:
        """Instruções para configurar webhook na Meta."""
        return f"""
## Configuração do Webhook na Meta Cloud API

1. Acesse https://developers.facebook.com/apps/
2. Selecione seu app → **WhatsApp** → **Configuration**
3. Em **Webhook**, clique em **Edit**
4. Configure:
   - **Callback URL**: `{webhook_url}`
   - **Verify Token**: (use o mesmo configurado no StackPilot)
5. Clique em **Verify and Save**
6. Inscreva-se nos campos:
   - `messages`
   - `message_status` (opcional)

**Importante**: O token de acesso deve ser permanente (System User Token).
"""
    
    async def download_media(self, media_id: str) -> tuple:
        """
        Baixa mídia do WhatsApp via Meta Graph API.

        A Meta Cloud API exige 2 chamadas:
        1. GET /{media_id} → retorna JSON com a URL temporária de download
        2. GET {url} → baixa os bytes do conteúdo

        Args:
            media_id: ID da mídia retornado no webhook

        Returns:
            Tuple[bytes, str]: (conteúdo_binário, mime_type)
        """
        try:
            # Passo 1: Obter URL de download
            async with httpx.AsyncClient(timeout=30.0) as client:
                meta_resp = await client.get(
                    f"{self.API_BASE_URL}/{media_id}",
                    headers={"Authorization": f"Bearer {self.api_token}"},
                )
                if meta_resp.status_code != 200:
                    raise RuntimeError(
                        f"Failed to get media URL: {meta_resp.status_code} - {meta_resp.text}"
                    )
                media_data = meta_resp.json()
                download_url = media_data.get("url")
                mime_type = media_data.get("mime_type", "audio/ogg")

                if not download_url:
                    raise RuntimeError("Media URL not found in API response")

                # Passo 2: Baixar o conteúdo
                dl_resp = await client.get(
                    download_url,
                    headers={"Authorization": f"Bearer {self.api_token}"},
                )
                if dl_resp.status_code != 200:
                    raise RuntimeError(
                        f"Failed to download media: {dl_resp.status_code}"
                    )

                logger.info(
                    f"[MetaCloud] Downloaded media {media_id}: "
                    f"{len(dl_resp.content) / 1024:.1f} KB ({mime_type})"
                )
                return dl_resp.content, mime_type

        except Exception as e:
            logger.exception(f"[MetaCloud] Error downloading media {media_id}: {e}")
            raise

    def _map_content_type(self, msg_type: str) -> ContentType:
        """Mapeia tipo de mensagem para ContentType."""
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
