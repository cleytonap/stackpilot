"""
MockOrchestrator - Versão mockada do QueryOrchestrator para testes.

Este módulo permite executar testes sem credenciais de API ou banco de dados,
retornando respostas pré-definidas em vez de fazer chamadas reais à API.

Uso:
    mock_orch = MockOrchestrator()
    mock_orch.set_mock_responses({
        "asaas_get_balance": {"success": True, "data": {"balance": 1500.00}}
    })
    response = await mock_orch.process_query_verified(user, "Qual meu saldo?")
"""

import logging
from typing import Dict, Any, Optional, List
from datetime import datetime

from app.orchestrator.verified_response import VerifiedResponse, create_verified_response
from app.verification.data_provenance import DataProvenance, SourceType

logger = logging.getLogger(__name__)


class MockUser:
    """Usuário mock para testes (sem banco de dados)"""

    def __init__(self, user_id: int = 1, email: str = "test@example.com"):
        self.id = user_id
        self.email = email
        self.name = "Test User"


class MockOrchestrator:
    """
    Orquestrador mockado que simula o comportamento do QueryOrchestrator
    sem fazer chamadas reais à API ou banco de dados.

    Características:
    - Não requer credenciais
    - Retorna respostas pré-definidas
    - Rastreia tool calls feitas
    - Gera DataProvenance apropriado
    - Compatível com a interface do QueryOrchestrator
    """

    def __init__(self):
        """Inicializa o orquestrador mockado"""
        self.mock_responses: Dict[str, Any] = {}
        self.tool_calls_history: List[str] = []

    def set_mock_responses(self, responses: Dict[str, Dict[str, Any]]) -> None:
        """
        Define as respostas mockadas para tool calls.

        Args:
            responses: Dicionário mapeando tool_name -> mock_response
                      Ex: {"asaas_get_balance": {"success": True, "data": {...}}}
        """
        self.mock_responses = responses
        logger.info(f"[MockOrchestrator] Configured {len(responses)} mock responses")

    def reset(self) -> None:
        """Limpa histórico e mocks (útil entre testes)"""
        self.tool_calls_history.clear()
        self.mock_responses.clear()

    async def process_query_verified(
        self,
        user: Any,  # MockUser ou User real
        query: str,
        conversation_history: Optional[List[Dict[str, str]]] = None
    ) -> VerifiedResponse:
        """
        Processa uma query e retorna VerifiedResponse com proveniência.

        Este é o método principal usado pelos testes de avaliação.
        Simula o comportamento do QueryOrchestrator real.

        Args:
            user: Usuário (pode ser MockUser)
            query: Pergunta do usuário em português
            conversation_history: Histórico de conversa (ignorado no mock)

        Returns:
            VerifiedResponse com conteúdo mockado e proveniência apropriada
        """
        import time
        start_time = time.time()

        # Rastreia proveniência dos dados
        provenance = DataProvenance()
        tool_calls_made = []
        trace = []

        # Trace step 1: user query
        trace.append({"step": 1, "type": "user_query", "content": query})

        # Determina quais tools o LLM "chamaria" baseado na query
        # (simulação simplificada - um LLM real seria mais inteligente)
        tools_to_call = self._determine_tools_from_query(query)

        logger.info(f"[MockOrchestrator] Query: {query}")
        logger.info(f"[MockOrchestrator] Will call tools: {tools_to_call}")

        # Executa tool calls mockados
        tool_results = []
        for tool_name in tools_to_call:
            if tool_name in self.mock_responses:
                result = self.mock_responses[tool_name]
                tool_results.append(result)
                tool_calls_made.append(tool_name)
                self.tool_calls_history.append(tool_name)

                # Trace: tool call step
                trace.append({
                    "step": len(trace) + 1,
                    "type": "tool_call",
                    "tool_name": tool_name,
                    "arguments": {},
                    "result": result,
                })

                # Adiciona à proveniência se bem-sucedido
                if result.get("success", True):
                    # Extrai provider do tool name (ex: "asaas_get_balance" -> "asaas")
                    provider = tool_name.split("_")[0]
                    action = "_".join(tool_name.split("_")[1:])

                    provenance.add_from_api(
                        provider=provider,
                        action=action,
                        data=result.get("data", {}),
                        request_id=f"mock_{tool_name}"
                    )
            else:
                logger.warning(f"[MockOrchestrator] No mock response for {tool_name}")

        # Gera resposta do assistente baseada nos resultados
        content = self._generate_mock_response(query, tool_results, tools_to_call)

        # Se não houve tool calls, marca como LLM inference
        if not tool_calls_made:
            provenance.add_llm_inference(
                inference="Resposta baseada em conhecimento geral do assistente",
                confidence=0.7
            )

        # Trace: assistant response
        trace.append({
            "step": len(trace) + 1,
            "type": "assistant_response",
            "content": content,
        })

        execution_time_ms = int((time.time() - start_time) * 1000)

        return create_verified_response(
            content=content,
            provenance=provenance,
            tool_calls=tool_calls_made,
            execution_time_ms=execution_time_ms,
            trace=trace,
        )

    def _determine_tools_from_query(self, query: str) -> List[str]:
        """
        Determina quais tools seriam chamadas baseado na query.

        Esta é uma heurística simplificada. Em produção, o LLM
        faz esta determinação de forma mais inteligente.

        Args:
            query: Pergunta do usuário

        Returns:
            Lista de tool names que seriam chamadas
        """
        query_lower = query.lower()
        tools = []

        # Heurísticas para determinar tools
        if any(word in query_lower for word in ["saldo", "balance", "quanto"]):
            tools.append("asaas_get_balance")

        if any(word in query_lower for word in ["cobrança", "cobranca", "payment", "criar"]):
            # Se menciona cliente, cria cliente primeiro
            if any(word in query_lower for word in ["cliente", "customer", "cpf", "nome"]):
                tools.append("asaas_create_customer")
            tools.append("asaas_create_payment")

        if "listar" in query_lower or "list" in query_lower:
            if "cliente" in query_lower or "customer" in query_lower:
                tools.append("asaas_list_customers")
            elif "cobrança" in query_lower or "payment" in query_lower:
                tools.append("asaas_list_payments")

        return tools

    def _generate_mock_response(
        self,
        query: str,
        tool_results: List[Dict[str, Any]],
        tools_called: List[str]
    ) -> str:
        """
        Gera resposta do assistente baseada nos resultados das tool calls.

        Args:
            query: Query original do usuário
            tool_results: Resultados das tool calls
            tools_called: Nomes das tools que foram chamadas

        Returns:
            Resposta formatada em português
        """
        if not tool_results:
            return "Desculpe, não consegui processar sua solicitação."

        # Processa cada tool result e gera resposta apropriada
        responses = []

        for i, tool_name in enumerate(tools_called):
            if i >= len(tool_results):
                break

            result = tool_results[i]

            # Se falhou, retorna erro
            if not result.get("success", True):
                error = result.get("error", "Erro desconhecido")
                return f"Desculpe, ocorreu um erro: {error}"

            data = result.get("data", {})

            # Gera resposta baseada no tipo de tool
            if "get_balance" in tool_name:
                balance = data.get("balance", 0)
                responses.append(f"Seu saldo atual é R$ {balance:,.2f} ✅")

            elif "create_payment" in tool_name:
                value = data.get("value", 0)
                payment_id = data.get("id", "N/A")
                responses.append(
                    f"Cobrança criada com sucesso! ✅\n"
                    f"Valor: R$ {value:,.2f}\n"
                    f"ID: {payment_id}"
                )

            elif "create_customer" in tool_name:
                name = data.get("name", "N/A")
                customer_id = data.get("id", "N/A")
                responses.append(f"Cliente '{name}' cadastrado com sucesso! (ID: {customer_id})")

            elif "list_customers" in tool_name:
                customers = data.get("data", []) if isinstance(data, dict) else data
                count = len(customers) if isinstance(customers, list) else 0
                responses.append(f"Encontrei {count} cliente(s) cadastrado(s).")

            elif "list_payments" in tool_name:
                payments = data.get("data", []) if isinstance(data, dict) else data
                count = len(payments) if isinstance(payments, list) else 0
                responses.append(f"Encontrei {count} cobrança(s).")

            else:
                # Resposta genérica para tools desconhecidas
                responses.append(f"Operação '{tool_name}' executada com sucesso!")

        return "\n\n".join(responses)

    def get_tool_calls_history(self) -> List[str]:
        """
        Retorna histórico de tool calls feitas.

        Útil para assertivas de teste que verificam quais tools foram chamadas.

        Returns:
            Lista de nomes de tools chamadas nesta sessão
        """
        return self.tool_calls_history.copy()
