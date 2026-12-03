"""
MercadoPago Sandbox Agent - Integração com API do MercadoPago em ambiente de testes

Documentação oficial: https://www.mercadopago.com.br/developers/pt/reference
Ambiente: Sandbox (Testes)

O MercadoPago não possui uma URL de API separada para sandbox.
O sandbox funciona com credenciais de teste (test user / test access token)
acessando a mesma URL api.mercadopago.com.
"""

from .mercadopago import MercadoPagoAgent


class MercadoPagoSandboxAgent(MercadoPagoAgent):
    """
    Agent especializado na API do MercadoPago em ambiente Sandbox.

    Herda todas as funcionalidades do MercadoPagoAgent, mas usa
    autenticação via API key (access token de teste) em vez de OAuth.

    Use para:
    - Testes de integração
    - Desenvolvimento
    - Demonstrações sem dados reais
    """

    name = "mercadopago_sandbox"
    display_name = "Mercado Pago Sandbox"
    description = "Ambiente de testes do Mercado Pago - pagamentos, QR Code e cobranças"
    version = "1.0.0"

    # Sandbox uses direct access token (test credentials), not OAuth
    auth_type = "api_key"
    instructions = (
        "Acesse mercadopago.com.br/developers → Suas Integrações → "
        "Credenciais de teste → Access Token"
    )

    def get_setup_message(self, link: str) -> str:
        return (
            f"Para conectar o *Mercado Pago Sandbox*, acesse o link abaixo e cole seu Access Token de teste:\n\n"
            f"🔗 {link}\n\n"
            f"_(Link seguro, válido por 30 min)_\n\n"
            f"📋 *Como obter o Access Token de teste:*\n"
            f"1. Entre em mercadopago.com.br/developers\n"
            f"2. Suas Integrações → Credenciais\n"
            f"3. Copie o *Access Token de teste*\n"
            f"4. Cole no link acima"
        )
