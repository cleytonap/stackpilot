"""
Asaas Sandbox Agent - Integração com API do Asaas em ambiente de testes

Documentação oficial: https://docs.asaas.com/reference/
Ambiente: Sandbox (Testes)
"""

from .asaas import AsaasAgent


class AsaasSandboxAgent(AsaasAgent):
    """
    Agent especializado na API do Asaas em ambiente Sandbox.
    
    Herda todas as funcionalidades do AsaasAgent, mas aponta
    para o ambiente de testes do Asaas.
    
    Use para:
    - Testes de integração
    - Desenvolvimento
    - Demonstrações sem dados reais
    """
    
    name = "asaas_sandbox"
    display_name = "Asaas Sandbox"
    description = "Ambiente de testes do Asaas - cobranças, clientes e pagamentos"
    version = "1.0.0"
    instructions = "Acesse sandbox.asaas.com → Configurações → Integrações → API Key"

    # Ambiente Sandbox
    BASE_URL = "https://api-sandbox.asaas.com/v3"

    def get_setup_message(self, link: str) -> str:
        return (
            f"Para conectar o *Asaas Sandbox*, acesse o link abaixo e cole sua API Key:\n\n"
            f"🔗 {link}\n\n"
            f"_(Link seguro, válido por 30 min)_\n\n"
            f"📋 *Como obter a API Key do Sandbox:*\n"
            f"1. Entre em sandbox.asaas.com\n"
            f"2. Configurações → Integrações → API Key\n"
            f"3. Copie e cole no link acima"
        )
