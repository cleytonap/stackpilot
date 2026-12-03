"""
Motor de assertivas para validação de respostas.

Este módulo implementa a verificação de todas as assertivas suportadas:
- Conteúdo (contains, not_contains, regex)
- Comportamento (tool_calls_made, tool_call_order)
- Proveniência (is_verified, confidence_min)
- Performance (execution_time_max_ms)
- LLM Judge (fidelidade, completude, alucinação, critérios customizados)
"""

import re
import logging
from typing import Any, Dict, List, Optional

from app.eval_engine.test_case import Assertions, AssertionResult
from app.orchestrator.verified_response import VerifiedResponse

logger = logging.getLogger(__name__)


class AssertionEngine:
    """
    Motor de validação de assertivas.

    Verifica se uma resposta do assistente atende às expectativas
    definidas no caso de teste.
    """

    def __init__(self, llm_judge=None):
        """
        Inicializa o motor de assertivas.

        Args:
            llm_judge: Instância de LLMJudge para avaliações semânticas (opcional)
        """
        self.llm_judge = llm_judge

    async def check_assertions(
        self,
        assertions: Assertions,
        response: VerifiedResponse,
        tool_calls_made: Optional[List[str]] = None,
        user_input: str = "",
        tool_call_data: Optional[Dict[str, Any]] = None,
    ) -> List[AssertionResult]:
        """
        Verifica todas as assertivas contra a resposta.

        Args:
            assertions: Assertivas a verificar
            response: Resposta do assistente
            tool_calls_made: Lista de tools que foram chamadas
            user_input: Pergunta original do usuario (para LLM judge)
            tool_call_data: Dados brutos das tool calls (para LLM judge)

        Returns:
            Lista de resultados de assertivas (todas, passadas e falhadas)
        """
        results = []

        # Tool calls feitas (pode vir do response ou ser passado explicitamente)
        if tool_calls_made is None:
            tool_calls_made = response.tool_calls_made

        # 1. Assertivas de conteúdo
        if assertions.contains is not None:
            results.append(self._check_contains(
                assertions.contains,
                response.content
            ))

        if assertions.contains_any is not None:
            results.append(self._check_contains_any(
                assertions.contains_any,
                response.content
            ))

        if assertions.not_contains is not None:
            results.append(self._check_not_contains(
                assertions.not_contains,
                response.content
            ))

        if assertions.not_contains_any is not None:
            results.append(self._check_not_contains_any(
                assertions.not_contains_any,
                response.content
            ))

        if assertions.regex_match is not None:
            results.append(self._check_regex(
                assertions.regex_match,
                response.content
            ))

        # 2. Assertivas de comportamento
        if assertions.tool_calls_made is not None:
            results.append(self._check_tool_calls_made(
                assertions.tool_calls_made,
                tool_calls_made
            ))

        if assertions.tool_call_count is not None:
            results.append(self._check_tool_call_count(
                assertions.tool_call_count,
                tool_calls_made
            ))

        if assertions.tool_call_order is not None:
            results.append(self._check_tool_call_order(
                assertions.tool_call_order,
                tool_calls_made
            ))

        # 3. Assertivas de proveniência
        if assertions.is_verified is not None:
            results.append(self._check_is_verified(
                assertions.is_verified,
                response.is_verified
            ))

        if assertions.confidence_min is not None:
            results.append(self._check_confidence_min(
                assertions.confidence_min,
                response.confidence_score
            ))

        if assertions.providers_used is not None:
            results.append(self._check_providers_used(
                assertions.providers_used,
                response.providers_used
            ))

        if assertions.has_llm_inference is not None:
            results.append(self._check_has_llm_inference(
                assertions.has_llm_inference,
                response.provenance
            ))

        # 4. Assertivas estruturadas (verification block)
        if assertions.verification is not None:
            results.extend(self._check_verification_block(
                assertions.verification,
                response
            ))

        # 5. Assertivas de performance
        if assertions.execution_time_max_ms is not None:
            results.append(self._check_execution_time(
                assertions.execution_time_max_ms,
                response.execution_time_ms
            ))

        # 6. LLM Judge assertions (semanticas)
        if assertions.judge_standard is not None and self.llm_judge:
            judge_results = await self._check_judge_standard(
                assertions.judge_standard,
                user_input,
                response.content,
                tool_call_data or self._extract_tool_data(response),
            )
            results.extend(judge_results)

        if assertions.judge_custom is not None and self.llm_judge:
            judge_result = await self._check_judge_custom(
                assertions.judge_custom,
                user_input,
                response.content,
                tool_call_data or self._extract_tool_data(response),
            )
            results.append(judge_result)

        return results

    # ========== LLM Judge Assertions ==========

    def _extract_tool_data(self, response: VerifiedResponse) -> Dict[str, Any]:
        """Extrai dados brutos das tool calls a partir da provenance."""
        tool_data = {}
        for source in response.provenance.sources:
            if source.raw_data and source.source_type.value == "api_response":
                key = f"{source.provider}_{source.action}"
                if key in tool_data:
                    # Se já existe, transforma em lista para não sobrescrever
                    if not isinstance(tool_data[key], list):
                        tool_data[key] = [tool_data[key]]
                    tool_data[key].append(source.raw_data)
                else:
                    tool_data[key] = source.raw_data
        return tool_data

    async def _check_judge_standard(
        self,
        judge_config: Dict[str, Any],
        user_input: str,
        response_content: str,
        tool_call_data: Dict[str, Any],
    ) -> List[AssertionResult]:
        """
        Standard multi-criteria evaluation via LLM judge.

        Verifica: fidelidade, completude, alucinacao, adequacao.
        """
        rubrics = judge_config.get("rubrics") or judge_config.get("criteria", ["fidelidade", "completude", "alucinacao"])

        try:
            verdict = await self.llm_judge.judge_standard(
                user_input=user_input,
                response_content=response_content,
                tool_call_data=tool_call_data,
            )

            results = []
            for rubric in rubrics:
                criterion_result = verdict.criteria_results.get(rubric, "PASS")
                passed = criterion_result == "PASS"

                cache_label = " (cached)" if verdict.cached else ""
                results.append(AssertionResult(
                    assertion_type=f"judge_{rubric}",
                    passed=passed,
                    expected="PASS",
                    actual=criterion_result,
                    message=f"Judge {rubric}: {criterion_result}{cache_label}"
                    + (f" - {verdict.reasoning}" if not passed else ""),
                ))

            return results

        except Exception as e:
            logger.error(f"[AssertionEngine] Judge standard error: {e}")
            return [AssertionResult(
                assertion_type="judge_standard",
                passed=False,
                expected="PASS",
                actual="ERROR",
                message=f"Judge error: {str(e)}",
            )]

    async def _check_judge_custom(
        self,
        judge_config: Dict[str, Any],
        user_input: str,
        response_content: str,
        tool_call_data: Dict[str, Any],
    ) -> AssertionResult:
        """
        Executa avaliacao customizada via LLM judge.

        Suporta formato:
          "judge_custom": {"rubric": "...", "pass_if": "yes"}
        """
        rubric = judge_config.get("rubric") or judge_config.get("criteria", "")

        try:
            verdict = await self.llm_judge.judge_custom(
                user_input=user_input,
                response_content=response_content,
                criteria=rubric,
                tool_call_data=tool_call_data if tool_call_data else None,
            )

            cache_label = " (cached)" if verdict.cached else ""
            return AssertionResult(
                assertion_type="judge_custom",
                passed=verdict.passed,
                expected="PASS",
                actual="PASS" if verdict.passed else "FAIL",
                message=f"Judge Custom: {'PASS' if verdict.passed else 'FAIL'}{cache_label}"
                + (f" - {verdict.reasoning}" if verdict.reasoning else ""),
            )

        except Exception as e:
            logger.error(f"[AssertionEngine] LLM judge custom error: {e}")
            return AssertionResult(
                assertion_type="llm_judge",
                passed=False,
                expected="PASS",
                actual="ERROR",
                message=f"LLM Judge error: {str(e)}",
            )

    # ========== Assertivas de Conteúdo ==========

    def _check_contains(self, expected: List[str], content: str) -> AssertionResult:
        """
        Verifica se todas as strings esperadas estão presentes no conteúdo.

        Args:
            expected: Lista de strings que devem estar presentes
            content: Conteúdo da resposta

        Returns:
            AssertionResult indicando sucesso ou falha
        """
        missing = [s for s in expected if s not in content]

        if missing:
            return AssertionResult(
                assertion_type="contains",
                passed=False,
                expected=expected,
                actual=content[:200],  # Primeiros 200 chars
                message=f"Strings ausentes: {missing}"
            )

        return AssertionResult(
            assertion_type="contains",
            passed=True,
            expected=expected,
            actual=content[:200],
            message=f"Todas as {len(expected)} strings encontradas"
        )

    def _check_not_contains(self, forbidden: List[str], content: str) -> AssertionResult:
        """
        Verifica se nenhuma das strings proibidas está presente.

        Args:
            forbidden: Lista de strings que NÃO devem estar presentes
            content: Conteúdo da resposta

        Returns:
            AssertionResult indicando sucesso ou falha
        """
        found = [s for s in forbidden if s in content]

        if found:
            return AssertionResult(
                assertion_type="not_contains",
                passed=False,
                expected=f"Nenhuma de {forbidden}",
                actual=content[:200],
                message=f"Strings proibidas encontradas: {found}"
            )

        return AssertionResult(
            assertion_type="not_contains",
            passed=True,
            expected=f"Nenhuma de {forbidden}",
            actual=content[:200],
            message=f"Nenhuma string proibida encontrada ({len(forbidden)} verificadas)"
        )

    def _check_contains_any(self, expected: List[str], content: str) -> AssertionResult:
        """
        Verifica se pelo menos uma das strings esperadas está presente (lógica OR).

        Args:
            expected: Lista de strings (pelo menos uma deve estar presente)
            content: Conteúdo da resposta

        Returns:
            AssertionResult indicando sucesso ou falha
        """
        found = [s for s in expected if s in content]

        if not found:
            return AssertionResult(
                assertion_type="contains_any",
                passed=False,
                expected=f"Pelo menos uma de {expected}",
                actual=content[:200],
                message=f"Nenhuma das {len(expected)} strings foi encontrada"
            )

        return AssertionResult(
            assertion_type="contains_any",
            passed=True,
            expected=f"Pelo menos uma de {expected}",
            actual=content[:200],
            message=f"Encontrada(s): {found}"
        )

    def _check_not_contains_any(self, forbidden: List[str], content: str) -> AssertionResult:
        """
        Verifica se pelo menos uma das strings proibidas NÃO está presente.

        Útil para validar que pelo menos uma alternativa foi evitada.

        Args:
            forbidden: Lista de strings (pelo menos uma NÃO deve estar)
            content: Conteúdo da resposta

        Returns:
            AssertionResult indicando sucesso ou falha
        """
        not_found = [s for s in forbidden if s not in content]

        if not not_found:
            # Todas as strings proibidas foram encontradas
            return AssertionResult(
                assertion_type="not_contains_any",
                passed=False,
                expected=f"Pelo menos uma de {forbidden} ausente",
                actual=content[:200],
                message=f"Todas as {len(forbidden)} strings proibidas estão presentes"
            )

        return AssertionResult(
            assertion_type="not_contains_any",
            passed=True,
            expected=f"Pelo menos uma de {forbidden} ausente",
            actual=content[:200],
            message=f"Ausente(s): {not_found}"
        )

    def _check_regex(self, pattern: str, content: str) -> AssertionResult:
        """
        Verifica se o padrão regex corresponde ao conteúdo.

        Args:
            pattern: Padrão regex
            content: Conteúdo da resposta

        Returns:
            AssertionResult indicando sucesso ou falha
        """
        try:
            match = re.search(pattern, content)
            if match:
                return AssertionResult(
                    assertion_type="regex_match",
                    passed=True,
                    expected=pattern,
                    actual=match.group(0),
                    message=f"Regex match: '{match.group(0)}'"
                )
            else:
                return AssertionResult(
                    assertion_type="regex_match",
                    passed=False,
                    expected=pattern,
                    actual=content[:200],
                    message="Regex não encontrado no conteúdo"
                )
        except re.error as e:
            return AssertionResult(
                assertion_type="regex_match",
                passed=False,
                expected=pattern,
                actual=None,
                message=f"Regex inválido: {e}"
            )

    # ========== Assertivas de Comportamento ==========

    def _check_tool_calls_made(
        self,
        expected: List[str],
        actual: List[str]
    ) -> AssertionResult:
        """
        Verifica se as tools esperadas foram (ou não foram) chamadas.

        Semântica:
          - expected=[]       → nenhuma tool deve ter sido chamada (strict zero)
          - expected=[t, ...] → todas as tools listadas devem ter sido chamadas (subset)

        Args:
            expected: Lista de tools que deveriam ter sido chamadas
            actual: Lista de tools que foram realmente chamadas

        Returns:
            AssertionResult indicando sucesso ou falha
        """
        # Caso especial: lista vazia significa "nenhuma tool deve ter sido chamada"
        if not expected:
            if actual:
                return AssertionResult(
                    assertion_type="tool_calls_made",
                    passed=False,
                    expected=expected,
                    actual=actual,
                    message=f"Esperado zero tool calls, mas foram executadas: {actual}"
                )
            return AssertionResult(
                assertion_type="tool_calls_made",
                passed=True,
                expected=expected,
                actual=actual,
                message="Nenhuma tool foi chamada conforme esperado"
            )

        missing = [t for t in expected if t not in actual]

        if missing:
            return AssertionResult(
                assertion_type="tool_calls_made",
                passed=False,
                expected=expected,
                actual=actual,
                message=f"Tools não chamadas: {missing}"
            )

        return AssertionResult(
            assertion_type="tool_calls_made",
            passed=True,
            expected=expected,
            actual=actual,
            message=f"Todas as {len(expected)} tools foram chamadas"
        )

    def _check_tool_call_count(self, expected: int, actual: List[str]) -> AssertionResult:
        """
        Verifica se o número de tool calls é o esperado.

        Args:
            expected: Número esperado de tool calls
            actual: Lista de tools chamadas

        Returns:
            AssertionResult indicando sucesso ou falha
        """
        actual_count = len(actual)

        if actual_count != expected:
            return AssertionResult(
                assertion_type="tool_call_count",
                passed=False,
                expected=expected,
                actual=actual_count,
                message=f"Esperado {expected} tool calls, obteve {actual_count}"
            )

        return AssertionResult(
            assertion_type="tool_call_count",
            passed=True,
            expected=expected,
            actual=actual_count,
            message=f"Número correto de tool calls: {expected}"
        )

    def _check_tool_call_order(
        self,
        expected: List[str],
        actual: List[str]
    ) -> AssertionResult:
        """
        Verifica se as tools foram chamadas na ordem correta.

        Args:
            expected: Ordem esperada das tool calls
            actual: Ordem real das tool calls

        Returns:
            AssertionResult indicando sucesso ou falha
        """
        if actual != expected:
            return AssertionResult(
                assertion_type="tool_call_order",
                passed=False,
                expected=expected,
                actual=actual,
                message=f"Ordem incorreta. Esperado: {expected}, Obteve: {actual}"
            )

        return AssertionResult(
            assertion_type="tool_call_order",
            passed=True,
            expected=expected,
            actual=actual,
            message="Tools chamadas na ordem correta"
        )

    # ========== Assertivas de Proveniência ==========

    def _check_is_verified(self, expected: bool, actual: bool) -> AssertionResult:
        """
        Verifica se a resposta está verificada (sem LLM inferences).

        Args:
            expected: Se deveria estar verificado
            actual: Se está realmente verificado

        Returns:
            AssertionResult indicando sucesso ou falha
        """
        if actual != expected:
            return AssertionResult(
                assertion_type="is_verified",
                passed=False,
                expected=expected,
                actual=actual,
                message=f"Esperado is_verified={expected}, obteve {actual}"
            )

        return AssertionResult(
            assertion_type="is_verified",
            passed=True,
            expected=expected,
            actual=actual,
            message=f"is_verified correto: {actual}"
        )

    def _check_confidence_min(self, min_score: float, actual: float) -> AssertionResult:
        """
        Verifica se o score de confiança atende ao mínimo.

        Args:
            min_score: Score mínimo esperado (0-1)
            actual: Score real

        Returns:
            AssertionResult indicando sucesso ou falha
        """
        if actual < min_score:
            return AssertionResult(
                assertion_type="confidence_min",
                passed=False,
                expected=f">= {min_score}",
                actual=actual,
                message=f"Confiança muito baixa: {actual:.2f} < {min_score:.2f}"
            )

        return AssertionResult(
            assertion_type="confidence_min",
            passed=True,
            expected=f">= {min_score}",
            actual=actual,
            message=f"Confiança adequada: {actual:.2f}"
        )

    def _check_providers_used(
        self,
        expected: List[str],
        actual: List[str]
    ) -> AssertionResult:
        """
        Verifica se os providers esperados foram usados.

        Args:
            expected: Lista de providers que deveriam ter sido usados
            actual: Lista de providers realmente usados

        Returns:
            AssertionResult indicando sucesso ou falha
        """
        missing = [p for p in expected if p not in actual]

        if missing:
            return AssertionResult(
                assertion_type="providers_used",
                passed=False,
                expected=expected,
                actual=actual,
                message=f"Providers não usados: {missing}"
            )

        return AssertionResult(
            assertion_type="providers_used",
            passed=True,
            expected=expected,
            actual=actual,
            message=f"Todos os providers usados: {expected}"
        )

    def _check_has_llm_inference(
        self,
        expected: bool,
        provenance
    ) -> AssertionResult:
        """
        Verifica se há inferências do LLM na resposta.

        Args:
            expected: Se deveria haver inferências
            provenance: DataProvenance da resposta

        Returns:
            AssertionResult indicando sucesso ou falha
        """
        actual = provenance.has_unverified_data()

        if actual != expected:
            return AssertionResult(
                assertion_type="has_llm_inference",
                passed=False,
                expected=expected,
                actual=actual,
                message=f"Esperado has_llm_inference={expected}, obteve {actual}"
            )

        return AssertionResult(
            assertion_type="has_llm_inference",
            passed=True,
            expected=expected,
            actual=actual,
            message=f"has_llm_inference correto: {actual}"
        )

    def _check_verification_block(
        self,
        verification: dict,
        response: VerifiedResponse
    ) -> List[AssertionResult]:
        """
        Verifica bloco de verificação estruturado.

        O bloco 'verification' permite agrupar múltiplas assertivas
        de proveniência em um único objeto.

        Args:
            verification: Dicionário com assertivas de verificação
            response: Resposta verificada

        Returns:
            Lista de AssertionResults para cada sub-assertiva
        """
        results = []

        # is_verified
        if "is_verified" in verification:
            results.append(self._check_is_verified(
                verification["is_verified"],
                response.is_verified
            ))

        # confidence_min
        if "confidence_min" in verification:
            results.append(self._check_confidence_min(
                verification["confidence_min"],
                response.confidence_score
            ))

        # providers_used
        if "providers_used" in verification:
            results.append(self._check_providers_used(
                verification["providers_used"],
                response.providers_used
            ))

        return results

    # ========== Assertivas de Performance ==========

    def _check_execution_time(
        self,
        max_ms: int,
        actual_ms: int
    ) -> AssertionResult:
        """
        Verifica se o tempo de execução está dentro do limite.

        Args:
            max_ms: Tempo máximo permitido em milissegundos
            actual_ms: Tempo real de execução

        Returns:
            AssertionResult indicando sucesso ou falha
        """
        if actual_ms > max_ms:
            return AssertionResult(
                assertion_type="execution_time_max_ms",
                passed=False,
                expected=f"<= {max_ms}ms",
                actual=f"{actual_ms}ms",
                message=f"Execução muito lenta: {actual_ms}ms > {max_ms}ms"
            )

        return AssertionResult(
            assertion_type="execution_time_max_ms",
            passed=True,
            expected=f"<= {max_ms}ms",
            actual=f"{actual_ms}ms",
            message=f"Tempo de execução OK: {actual_ms}ms"
        )
