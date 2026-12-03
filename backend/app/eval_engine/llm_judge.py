"""
LLM-as-Judge - Avaliacao semantica de respostas usando LLM.

Este modulo implementa o padrao LLM-as-Judge para validar aspectos
semanticos das respostas que nao podem ser verificados programaticamente:
- Fidelidade: os dados da API foram representados corretamente?
- Completude: as informacoes principais foram comunicadas?
- Alucinacao: a resposta contem dados que NAO vieram da API?
- Adequacao: erros e listas vazias foram comunicados adequadamente?
- Tom/estilo: a resposta e profissional e clara?

O modelo do judge e configurado via EVAL_JUDGE_MODEL no .env.
Usa LLMFactory para suportar qualquer provider (Claude, OpenAI, Gemini).
"""

import json
import hashlib
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


# Prompts are loaded from YAML files via the Prompt Registry.
# See app/prompts/templates/ for prompt definitions and version history.


# ========== Data Structures ==========

@dataclass
class JudgeCriteria:
    """Configuracao de um criterio de avaliacao do judge."""
    criteria: str
    context_tools: Optional[List[str]] = None

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "JudgeCriteria":
        if isinstance(data, str):
            return cls(criteria=data)
        return cls(
            criteria=data.get("criteria", ""),
            context_tools=data.get("context_tools"),
        )


@dataclass
class JudgeVerdict:
    """Resultado da avaliacao do LLM judge."""
    passed: bool
    criteria_results: Dict[str, str] = field(default_factory=dict)
    reasoning: str = ""
    model_used: str = ""
    cached: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "passed": self.passed,
            "criteria_results": self.criteria_results,
            "reasoning": self.reasoning,
            "model_used": self.model_used,
            "cached": self.cached,
        }


# ========== Helpers ==========

def detect_provider(model_id: str) -> str:
    """Detect LLM provider from model ID prefix."""
    if model_id.startswith("gpt"):
        return "openai"
    elif model_id.startswith("gemini"):
        return "gemini"
    return "claude"


# ========== Cache ==========

class JudgeCache:
    """Cache de resultados do judge para evitar chamadas repetidas."""

    def __init__(self, cache_path: str = "evals/results/judge_cache.json"):
        self.cache_path = Path(cache_path)
        self._cache: Dict[str, Dict[str, Any]] = {}
        self._load()

    def _load(self):
        if self.cache_path.exists():
            try:
                with open(self.cache_path, "r", encoding="utf-8") as f:
                    self._cache = json.load(f)
                logger.info(f"[JudgeCache] Loaded {len(self._cache)} cached results")
            except (json.JSONDecodeError, IOError):
                self._cache = {}

    def _save(self):
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.cache_path, "w", encoding="utf-8") as f:
            json.dump(self._cache, f, indent=2, ensure_ascii=False)

    @staticmethod
    def _make_key(user_input: str, response: str, criteria: str, tool_call_data: Optional[Dict[str, Any]] = None) -> str:
        tool_data_str = ""
        if tool_call_data:
            # Serializa para garantir que mudanças nos dados da API invalidem o cache
            tool_data_str = json.dumps(tool_call_data, sort_keys=True, default=str)
        
        content = f"{user_input}|{response}|{criteria}|{tool_data_str}"
        return hashlib.sha256(content.encode()).hexdigest()[:24]

    def get(self, user_input: str, response: str, criteria: str, tool_call_data: Optional[Dict[str, Any]] = None) -> Optional[JudgeVerdict]:
        key = self._make_key(user_input, response, criteria, tool_call_data)
        if key in self._cache:
            data = self._cache[key]
            return JudgeVerdict(
                passed=data["passed"],
                criteria_results=data.get("criteria_results", {}),
                reasoning=data.get("reasoning", ""),
                model_used=data.get("model_used", ""),
                cached=True,
            )
        return None

    def put(self, user_input: str, response: str, criteria: str, verdict: JudgeVerdict, tool_call_data: Optional[Dict[str, Any]] = None):
        key = self._make_key(user_input, response, criteria, tool_call_data)
        self._cache[key] = verdict.to_dict()
        self._save()


# ========== LLM Judge ==========

class LLMJudge:
    """
    Motor de avaliacao semantica usando LLM.

    Usa LLMFactory para criar o provider, suportando Claude, OpenAI, Gemini
    ou qualquer provider futuro. O modelo e configurado globalmente via
    EVAL_JUDGE_MODEL no .env.

    Suporta dois modos:
    - Fidelity check: verifica se a resposta e fiel aos dados da API
    - Custom criteria: avalia contra criterios arbitrarios
    """

    def __init__(self, api_key: str, default_model: str = "claude-3-haiku-20240307", cache_enabled: bool = True):
        self.api_key = api_key
        self.default_model = default_model
        self.cache = JudgeCache() if cache_enabled else None
        self._provider = None  # lazy singleton — reused across calls, closed in aclose()

    def _get_provider(self):
        """Retorna o LLM provider do judge (cria uma única vez)."""
        if self._provider is None:
            from app.llm.factory import LLMFactory
            provider = detect_provider(self.default_model)
            self._provider = LLMFactory.create(provider=provider, api_key=self.api_key, model=self.default_model)
        return self._provider

    async def aclose(self) -> None:
        """Fecha o cliente HTTP do provider. Chamar antes do event loop fechar."""
        if self._provider is not None:
            await self._provider.aclose()
            self._provider = None

    async def judge_standard(
        self,
        user_input: str,
        response_content: str,
        tool_call_data: Dict[str, Any],
    ) -> JudgeVerdict:
        """
        Standard multi-criteria evaluation against API data.

        Verifica: fidelidade, completude, alucinacao, adequacao.

        Args:
            user_input: Pergunta original do usuario
            response_content: Resposta do assistente
            tool_call_data: Dados retornados pelas tool calls

        Returns:
            JudgeVerdict com resultado por criterio
        """
        criteria_key = "standard_check"

        # Check cache
        if self.cache:
            cached = self.cache.get(user_input, response_content, criteria_key, tool_call_data)
            if cached:
                logger.info("[LLMJudge] Cache hit for standard check")
                return cached

        # Build prompt from registry
        from app.prompts import get_prompt_registry
        tool_data_str = json.dumps(tool_call_data, indent=2, ensure_ascii=False, default=str)
        prompt = get_prompt_registry().render(
            "judge_standard",
            user_input=user_input,
            tool_call_data=tool_data_str,
            response=response_content,
        )

        # Call LLM
        verdict = await self._call_judge(prompt)

        # Cache result
        if self.cache:
            self.cache.put(user_input, response_content, criteria_key, verdict, tool_call_data)

        return verdict

    async def judge_custom(
        self,
        user_input: str,
        response_content: str,
        criteria: str,
        tool_call_data: Optional[Dict[str, Any]] = None,
    ) -> JudgeVerdict:
        """
        Avalia a resposta contra um criterio customizado.

        Args:
            user_input: Pergunta original do usuario
            response_content: Resposta do assistente
            criteria: Criterio de avaliacao em texto livre
            tool_call_data: Dados das tool calls (opcional, para contexto)

        Returns:
            JudgeVerdict com passed/failed e reasoning
        """
        # Check cache
        if self.cache:
            cached = self.cache.get(user_input, response_content, criteria, tool_call_data)
            if cached:
                logger.info("[LLMJudge] Cache hit for custom criteria")
                return cached

        # Build tool data section
        tool_data_section = ""
        if tool_call_data:
            tool_data_str = json.dumps(tool_call_data, indent=2, ensure_ascii=False, default=str)
            tool_data_section = f"DADOS RETORNADOS PELA API (tool calls):\n{tool_data_str}\n"

        from app.prompts import get_prompt_registry
        prompt = get_prompt_registry().render(
            "judge_custom",
            user_input=user_input,
            tool_data_section=tool_data_section,
            response=response_content,
            criteria=criteria,
        )

        verdict = await self._call_judge(prompt, is_custom=True)

        # Cache result
        if self.cache:
            self.cache.put(user_input, response_content, criteria, verdict, tool_call_data)

        return verdict

    async def _call_judge(
        self,
        prompt: str,
        is_custom: bool = False,
    ) -> JudgeVerdict:
        """Faz a chamada ao LLM judge e parseia a resposta."""
        from app.llm.base import LLMMessage

        from app.prompts import get_prompt_registry

        provider = self._get_provider()

        messages = [
            LLMMessage(role="system", content=get_prompt_registry().render("judge_system")),
            LLMMessage(role="user", content=prompt),
        ]

        try:
            response = await provider.generate(
                messages=messages,
                tools=None,
                temperature=0.0,
                max_tokens=2000,
                thinking_budget=0,
            )

            return self._parse_verdict(response.content, is_custom)

        except Exception as e:
            logger.error(f"[LLMJudge] Error calling judge: {e}")
            return JudgeVerdict(
                passed=False,
                reasoning=f"Judge error: {str(e)}",
                model_used=self.default_model,
            )

    def _parse_verdict(self, raw_response: str, is_custom: bool = False) -> JudgeVerdict:
        """Parseia a resposta JSON do judge."""
        try:
            # Extract JSON from response (handle markdown code blocks and raw text)
            content = raw_response.strip()

            # 1. Se usar markdown, extrai o conteúdo do PRIMEIRO bloco de código
            # (evita capturar notas/observações que o modelo adiciona após o bloco)
            import re
            code_block_match = re.search(r'```(?:json)?\s*\n(.*?)\n```', content, re.DOTALL)
            if code_block_match:
                content = code_block_match.group(1).strip()

            # 2. Se houver texto extra ao redor do JSON, extrai o primeiro objeto completo
            json_match = re.search(r'(\{.*\})', content, re.DOTALL)
            if json_match:
                content = json_match.group(1).strip()

            # strict=False allows literal newlines and tabs inside strings (common in Gemini responses)
            data = json.loads(content, strict=False)

            if is_custom:
                # Custom criteria: {"passed": true/false, "reasoning": "..."}
                passed = data.get("passed", False)
                if isinstance(passed, str):
                    passed = passed.lower() in ("true", "yes", "sim", "pass")
                return JudgeVerdict(
                    passed=passed,
                    criteria_results={"custom": "PASS" if passed else "FAIL"},
                    reasoning=data.get("reasoning", ""),
                    model_used=self.default_model,
                )
            else:
                # Fidelity check: {"fidelidade": "PASS", ...}
                criteria_results = {}
                all_passed = True
                for key in ["fidelidade", "completude", "alucinacao", "adequacao"]:
                    result = data.get(key, "PASS")
                    if isinstance(result, bool):
                        result = "PASS" if result else "FAIL"
                    result = result.upper()
                    criteria_results[key] = result
                    if result == "FAIL":
                        all_passed = False

                return JudgeVerdict(
                    passed=all_passed,
                    criteria_results=criteria_results,
                    reasoning=data.get("reasoning", ""),
                    model_used=self.default_model,
                )

        except (json.JSONDecodeError, KeyError, TypeError) as e:
            logger.warning(f"[LLMJudge] Failed to parse verdict: {e}. Raw: {raw_response[:500]}")
            return JudgeVerdict(
                passed=False,
                reasoning=f"Failed to parse judge response. Raw: {raw_response[:200]}...",
                model_used=self.default_model,
            )
