"""
Estrutura de dados para casos de teste do sistema de avaliação.

Define os tipos e classes que representam:
- Casos de teste individuais
- Resultados de execução
- Assertivas e expectativas
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from enum import Enum


class TestMode(Enum):
    """Modo de execução do teste"""
    MOCK = "mock"           # Usa respostas mockadas
    SANDBOX = "sandbox"     # Usa API sandbox real
    BOTH = "both"           # Executa nos dois modos


@dataclass
class TraceStep:
    """
    A single step in the execution trace.

    Captures the full dialog flow: user query → tool calls → assistant response.
    For tool_call steps, includes arguments sent and result received.
    """
    step: int
    type: str              # "user_query", "tool_call", "assistant_response"
    content: Optional[str] = None         # for user_query / assistant_response
    tool_name: Optional[str] = None       # for tool_call
    arguments: Optional[Dict[str, Any]] = None  # for tool_call
    result: Optional[Dict[str, Any]] = None     # for tool_call

    def to_dict(self) -> Dict[str, Any]:
        d: Dict[str, Any] = {"step": self.step, "type": self.type}
        if self.content is not None:
            d["content"] = self.content
        if self.tool_name is not None:
            d["tool_name"] = self.tool_name
        if self.arguments is not None:
            d["arguments"] = self.arguments
        if self.result is not None:
            d["result"] = self.result
        return d


@dataclass
class MockResponse:
    """Resposta mockada de uma tool call"""
    success: bool
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


@dataclass
class Assertions:
    """
    Assertivas para validar a resposta do assistente.

    Suporta vários tipos de validação:
    - Conteúdo (contains, contains_any, not_contains, not_contains_any)
    - Comportamento (tool_calls_made, tool_call_order)
    - Proveniência (is_verified, confidence_min)
    - Performance (execution_time_max_ms)
    """

    # Assertivas de conteúdo
    contains: Optional[List[str]] = None          # Todas devem estar presentes (AND)
    contains_any: Optional[List[str]] = None      # Pelo menos uma deve estar presente (OR)
    not_contains: Optional[List[str]] = None      # Nenhuma deve estar presente
    not_contains_any: Optional[List[str]] = None  # Pelo menos uma NÃO deve estar presente
    regex_match: Optional[str] = None

    # Assertivas de comportamento
    tool_calls_made: Optional[List[str]] = None
    tool_call_count: Optional[int] = None
    tool_call_order: Optional[List[str]] = None

    # Assertivas de proveniência (única do StackPilot!)
    is_verified: Optional[bool] = None
    confidence_min: Optional[float] = None
    providers_used: Optional[List[str]] = None
    has_llm_inference: Optional[bool] = None

    # Assertivas estruturadas
    verification: Optional[Dict[str, Any]] = None

    # Performance
    execution_time_max_ms: Optional[int] = None

    # LLM Judge (avaliacao semantica)
    judge_standard: Optional[Dict[str, Any]] = None
    judge_custom: Optional[Dict[str, Any]] = None

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Assertions":
        """Cria Assertions a partir de dicionário do JSONL"""
        return cls(
            contains=data.get("contains"),
            contains_any=data.get("contains_any"),
            not_contains=data.get("not_contains"),
            not_contains_any=data.get("not_contains_any"),
            regex_match=data.get("regex_match"),
            tool_calls_made=data.get("tool_calls_made"),
            tool_call_count=data.get("tool_call_count"),
            tool_call_order=data.get("tool_call_order"),
            is_verified=data.get("is_verified"),
            confidence_min=data.get("confidence_min"),
            providers_used=data.get("providers_used"),
            has_llm_inference=data.get("has_llm_inference"),
            verification=data.get("verification"),
            execution_time_max_ms=data.get("execution_time_max_ms"),
            judge_standard=data.get("judge_standard") or data.get("judge"),
            judge_custom=data.get("judge_custom") or data.get("llm_judge"),
        )


@dataclass
class TestCase:
    """
    Representa um caso de teste individual.

    Carregado a partir de arquivos JSONL e usado pelo EvalRunner
    para executar testes e validar respostas.
    """

    id: str
    category: str
    mode: TestMode
    description: str
    input: str
    assertions: Assertions

    # Para modo mock
    mock_responses: Optional[Dict[str, MockResponse]] = None

    # Estado inicial a ser semeado antes do teste.
    # Chaves suportadas: seed_quota (int), plan_type (str), fallback_whatsapp (str|None)
    setup: Optional[Dict[str, Any]] = None

    # Metadados opcionais
    tags: List[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TestCase":
        """
        Carrega TestCase de um dicionário (linha do JSONL).

        Args:
            data: Dicionário com os campos do teste

        Returns:
            TestCase configurado e pronto para execução
        """
        # Parse mode
        mode_str = data.get("mode", "mock")
        mode = TestMode(mode_str)

        # Parse mock responses
        mock_responses = None
        if "mock_responses" in data:
            mock_responses = {}
            for tool_name, response_data in data["mock_responses"].items():
                mock_responses[tool_name] = MockResponse(
                    success=response_data.get("success", True),
                    data=response_data.get("data"),
                    error=response_data.get("error")
                )

        # Parse assertions
        assertions = Assertions.from_dict(data.get("assertions", {}))

        return cls(
            id=data["id"],
            category=data.get("category", "general"),
            mode=mode,
            description=data.get("description", ""),
            input=data["input"],
            assertions=assertions,
            mock_responses=mock_responses,
            setup=data.get("setup"),
            tags=data.get("tags", [])
        )


@dataclass
class AssertionResult:
    """Resultado de uma assertiva individual"""
    assertion_type: str     # Ex: "contains", "is_verified"
    passed: bool
    expected: Any
    actual: Any
    message: str            # Mensagem descritiva do resultado


@dataclass
class TestResult:
    """
    Resultado da execução de um teste.

    Contém todas as informações sobre o que foi executado,
    quais assertivas passaram/falharam, e métricas de performance.
    """

    test_id: str
    category: str
    passed: bool

    # Resposta do assistente
    response_content: str

    # Resultados das assertivas
    assertion_results: List[AssertionResult] = field(default_factory=list)

    # Metadados de execução
    execution_time_ms: int = 0
    tool_calls_made: List[str] = field(default_factory=list)

    # Proveniência (se disponível)
    is_verified: Optional[bool] = None
    confidence_score: Optional[float] = None
    providers_used: List[str] = field(default_factory=list)

    # Erro geral (se houver)
    error: Optional[str] = None

    # LLM Judge verdict (se disponivel)
    judge_verdict: Optional[Dict[str, Any]] = None

    # Execution trace (user_query → tool_calls → assistant_response)
    trace: List[Dict[str, Any]] = field(default_factory=list)

    # Original test info (for detailed results)
    input_query: str = ""
    description: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """Serializa para salvar em JSON"""
        result = {
            "test_id": self.test_id,
            "description": self.description,
            "category": self.category,
            "passed": self.passed,
            "input": self.input_query,
            "response": self.response_content,
            "trace": self.trace,
            "assertions": [
                {
                    "type": ar.assertion_type,
                    "passed": ar.passed,
                    "expected": ar.expected,
                    "actual": ar.actual,
                    "message": ar.message
                }
                for ar in self.assertion_results
            ],
            "provenance": {
                "is_verified": self.is_verified,
                "confidence": self.confidence_score,
                "providers": self.providers_used,
            },
            "execution_time_ms": self.execution_time_ms,
            "tool_calls_made": self.tool_calls_made,
            "error": self.error,
        }
        if self.judge_verdict:
            result["judge_verdict"] = self.judge_verdict
        return result

    def get_failure_summary(self) -> str:
        """Retorna resumo das falhas para debug"""
        if self.passed:
            return "✅ Teste passou"

        failed = [ar for ar in self.assertion_results if not ar.passed]
        summary = f"❌ {len(failed)} assertiva(s) falharam:\n"
        for ar in failed:
            summary += f"  - {ar.assertion_type}: {ar.message}\n"

        if self.error:
            summary += f"  - Erro geral: {self.error}\n"

        return summary


@dataclass
class EvalRunSummary:
    """
    Resumo de uma execução completa de testes.

    Usado para tracking histórico e métricas de qualidade.
    """

    run_id: str
    timestamp: str
    mode: str               # "mock" ou "sandbox"

    # Estatísticas
    total_tests: int
    passed_tests: int
    failed_tests: int
    pass_rate: float

    # Métricas agregadas
    avg_confidence: float = 0.0
    avg_execution_ms: int = 0

    # Falhas detalhadas
    failed_test_ids: List[str] = field(default_factory=list)

    # Metadados
    commit_hash: Optional[str] = None
    test_files: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Serializa para JSONL de histórico"""
        return {
            "run_id": self.run_id,
            "timestamp": self.timestamp,
            "mode": self.mode,
            "total": self.total_tests,
            "passed": self.passed_tests,
            "failed": self.failed_tests,
            "pass_rate": self.pass_rate,
            "avg_confidence": self.avg_confidence,
            "avg_execution_ms": self.avg_execution_ms,
            "failed_test_ids": self.failed_test_ids,
            "commit": self.commit_hash,
            "test_files": self.test_files
        }
