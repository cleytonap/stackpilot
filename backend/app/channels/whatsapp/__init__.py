"""
WhatsApp Channel Adapters

Suporta múltiplos provedores:
- 360dialog (recomendado para Brasil)
- Twilio
- Meta Cloud API (direto)
"""

from app.channels.whatsapp.dialog360 import Dialog360Adapter
from app.channels.whatsapp.twilio_adapter import TwilioWhatsAppAdapter
from app.channels.whatsapp.meta_cloud import MetaCloudAPIAdapter

__all__ = [
    "Dialog360Adapter",
    "TwilioWhatsAppAdapter",
    "MetaCloudAPIAdapter",
]
