"""
EvalRunner - Executor principal do sistema de avaliação.

Este módulo coordena a execução de testes de avaliação:
1. Carrega casos de teste de arquivos JSONL
2. Lê prerequisites do .suite.yaml companion
3. Provisiona usuário efêmero via FixtureManager
4. Executa cada teste com MockOrchestrator ou QueryOrchestrator real
5. Valida assertivas
6. Gera relatórios e métricas
7. Faz teardown do usuário efêmero

Uso:
    runner = EvalRunner()
    summary = await runner.run_all("evals/suites/core.jsonl")
    print(f"Pass rate: {summary.pass_rate * 100}%")
"""

import json
import logging
import os
import re
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional
from datetime import datetime
import subprocess

from app.eval_engine.test_case import (
    TestCase,
    TestResult,
    EvalRunSummary,
    TestMode
)
from app.eval_engine.mock_orchestrator import MockOrchestrator, MockUser
from app.eval_engine.assertions import AssertionEngine
from app.eval_engine.llm_judge import LLMJudge, detect_provider
from app.eval_engine.suite_manifest import SuiteManifest
from app.eval_engine.prerequisite_checker import PrerequisiteChecker
from app.eval_engine.fixture_manager import FixtureManager, FixtureContext

logger = logging.getLogger(__name__)


def get_sandbox_orchestrator():
    """
    Cria QueryOrchestrator real para modo sandbox.

    Inicializa todas as dependências necessárias:
    - LLM provider (Claude)
    - Agent registry
    - Database session

    Returns:
        Tuple of (QueryOrchestrator, database session)
    """
    from app.llm.factory import LLMFactory
    from app.agents.registry import get_agent_registry
    from app.db.session import SessionLocal
    from app.orchestrator.query_orchestrator import QueryOrchestrator
    from app.core.config import settings

    # Inicializa LLM provider (usa factory para respeitar configurações)
    llm = LLMFactory.create_from_config(settings)

    # Inicializa agent registry
    registry = get_agent_registry()

    # Inicializa database session
    db = SessionLocal()

    from app.orchestrator.agentic_loop import LoopConfig

    # Cria orchestrator com LoopConfig explícito para garantir budget adequado nos evals
    # (não passa por ai_config do banco — precisa ser configurado aqui diretamente)
    orchestrator = QueryOrchestrator(
        llm_provider=llm,
        agent_registry=registry,
        db=db,
        loop_config=LoopConfig(max_tokens=4000),
    )

    return orchestrator, db


class EvalRunner:
    """
    Executor de testes de avaliação.

    Responsável por:
    - Carregar testes de arquivos JSONL
    - Executar testes em modo mock ou sandbox
    - Validar assertivas
    - Gerar relatórios e métricas
    - Salvar histórico de execuções
    """

    def __init__(self, mode: str = "sandbox", judge_api_key: Optional[str] = None):
        """
        Inicializa o runner de avaliação.

        User provisioning is deferred to run_all()/run_multiple_files(),
        where the suite file path is known and the fixture can be set up
        based on the suite's prerequisites.

        Args:
            mode: Modo de execução ("mock" ou "sandbox")
            judge_api_key: API key para o LLM Judge (opcional, usa ANTHROPIC_API_KEY se não fornecida)
        """
        self.mode = mode
        self.db = None
        self.test_user = None
        self._run_id: str = uuid.uuid4().hex[:8]
        self._fixture_manager: Optional[FixtureManager] = None
        self._fixture_context: Optional[FixtureContext] = None
        self._redis = None  # shared async Redis client; closed in run_all/run_multiple_files

        # Inicializa LLM Judge (se API key disponível)
        self.llm_judge = self._init_judge(judge_api_key)
        self.assertion_engine = AssertionEngine(llm_judge=self.llm_judge)

        # Inicializa orchestrator baseado no modo
        if mode == "sandbox":
            logger.info("[EvalRunner] Inicializando em modo SANDBOX com LLM e APIs reais")
            self.orchestrator, self.db = get_sandbox_orchestrator()
            # User will be provisioned per-suite via FixtureManager
        else:
            logger.info("[EvalRunner] Inicializado em modo MOCK (não testa agente real)")
            self.orchestrator = MockOrchestrator()
            self.test_user = MockUser()

        logger.info(f"[EvalRunner] Modo: {mode}")

    # Maps provider name to the Settings attribute that holds its API key
    _PROVIDER_KEY_MAP = {
        "claude": "ANTHROPIC_API_KEY",
        "openai": "OPENAI_API_KEY",
        "gemini": "GOOGLE_API_KEY",
    }

    def _init_judge(self, api_key: Optional[str] = None) -> Optional[LLMJudge]:
        """
        Inicializa o LLM Judge se uma API key estiver disponível.

        Lê EVAL_JUDGE_MODEL via Settings (que já lê do .env).
        Fallback para os.getenv se Settings não puder ser importado.

        Args:
            api_key: API key explícita (override). Se não fornecida,
                     busca automaticamente a key do provider do modelo.

        Returns:
            LLMJudge ou None se não for possível inicializar
        """
        # 1. Determina modelo e API key via Settings (lê do .env automaticamente)
        try:
            from app.core.config import settings
            default_model = settings.EVAL_JUDGE_MODEL or "claude-3-haiku-20240307"
            if not api_key:
                provider = detect_provider(default_model)
                env_var = self._PROVIDER_KEY_MAP.get(provider, "ANTHROPIC_API_KEY")
                api_key = getattr(settings, env_var, None)
        except Exception:
            # Fallback: lê direto do ambiente (ex: rodando fora do app context)
            default_model = os.getenv("EVAL_JUDGE_MODEL", "claude-3-haiku-20240307")
            if not api_key:
                provider = detect_provider(default_model)
                env_var = self._PROVIDER_KEY_MAP.get(provider, "ANTHROPIC_API_KEY")
                api_key = os.getenv(env_var)

        if api_key:
            logger.info(f"[EvalRunner] LLM Judge inicializado (modelo: {default_model})")
            return LLMJudge(api_key=api_key, default_model=default_model, cache_enabled=True)

        provider = detect_provider(default_model)
        env_var = self._PROVIDER_KEY_MAP.get(provider, "ANTHROPIC_API_KEY")
        logger.warning(
            f"[EvalRunner] LLM Judge nao disponivel ({env_var} nao configurada). "
            "Testes com 'judge' ou 'llm_judge' serao ignorados."
        )
        return None

    async def cleanup(self):
        """Fecha todos os recursos async e sincronos do runner.

        Deve ser chamado com ``await`` de dentro do contexto async (antes do
        event loop fechar) para garantir que conexoes HTTP e Redis sejam
        encerradas corretamente, evitando RuntimeError: Event loop is closed.
        """
        self._teardown_fixture()
        if self._fixture_manager:
            self._fixture_manager.close()
            self._fixture_manager = None

        # Redis compartilhado (criado lazy em _reset_test_setup)
        if self._redis is not None:
            try:
                await self._redis.aclose()
            except Exception:
                pass
            self._redis = None

        # Safety-net: fecha eventual cliente Redis global do QuotaService
        # caso algum caminho tenha inicializado essa conexão.
        try:
            from app.services.quota_service import close_quota_redis
            await close_quota_redis()
        except Exception:
            pass

        # Cliente HTTP do LLM principal (sandbox mode)
        if self.mode == "sandbox":
            llm = getattr(self.orchestrator, "llm", None)
            if llm is not None:
                try:
                    await llm.aclose()
                except Exception:
                    pass

        # Cliente HTTP do LLM Judge
        if self.llm_judge is not None:
            try:
                await self.llm_judge.aclose()
            except Exception:
                pass

        if self.db:
            self.db.close()
            logger.info("[EvalRunner] Database session fechada")

    def _setup_fixture(
        self, suite_file: str, existing_user_email: Optional[str] = None
    ) -> None:
        """
        Load suite manifest, validate prerequisites, and provision user.

        If existing_user_email is provided, uses that user from the DB
        (no ephemeral provisioning, no prerequisite check).
        Otherwise, creates an ephemeral user as before.

        In mock mode, this is a no-op (MockUser is used instead).

        Args:
            suite_file: Path to the .jsonl suite file.
            existing_user_email: Email of an existing user to use (optional).
        """
        if self.mode == "mock":
            return

        # 1. Load suite manifest
        manifest = SuiteManifest.load(suite_file)

        # Resolve user: CLI override > YAML > ephemeral
        user_email = existing_user_email or manifest.user

        # 2. Initialize fixture manager (reuse DB session from orchestrator)
        self._fixture_manager = FixtureManager(db=self.db)

        # 3. Cleanup stale users from previous crashed runs
        stale_count = self._fixture_manager.cleanup_stale()
        if stale_count:
            print(f"🧹 Cleaned {stale_count} stale test user(s) from previous runs")

        if user_email:
            # Use existing user — skip prerequisite check
            self._fixture_context = self._fixture_manager.setup_existing_user(
                user_email
            )
            print(f"👤 Using existing user: {user_email}")
        else:
            # 4. Validate prerequisites (fail-fast)
            check_result = PrerequisiteChecker.validate(manifest, self.mode)

            # 5. Provision ephemeral user
            self._fixture_context = self._fixture_manager.setup(
                manifest, check_result
            )

        self.test_user = self._fixture_context.user
        self._run_id = self._fixture_context.run_id

        logger.info(
            f"[EvalRunner] Fixture ready: {self.test_user.email} "
            f"(credentials: {self._fixture_context.created_credentials})"
        )

    def _teardown_fixture(self) -> None:
        """Teardown the ephemeral user if one was provisioned."""
        if self._fixture_context and self._fixture_manager:
            self._fixture_manager.teardown(self._fixture_context)
            self._fixture_context = None
            self.test_user = None

    def load_tests(self, file_path: str) -> List[TestCase]:
        """
        Carrega casos de teste de um arquivo JSONL.

        Cada linha do arquivo é um JSON representando um TestCase.

        Args:
            file_path: Caminho para o arquivo JSONL

        Returns:
            Lista de TestCases carregados

        Raises:
            FileNotFoundError: Se o arquivo não existe
            json.JSONDecodeError: Se o arquivo tem JSON inválido
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Arquivo de testes não encontrado: {file_path}")

        tests = []
        with open(path, "r", encoding="utf-8") as f:
            for line_num, line in enumerate(f, 1):
                line = line.strip()
                if not line or line.startswith("#"):
                    # Ignora linhas vazias e comentários
                    continue

                try:
                    data = json.loads(line)
                    test_case = TestCase.from_dict(data)
                    tests.append(test_case)
                except json.JSONDecodeError as e:
                    logger.error(f"Erro no JSON linha {line_num}: {e}")
                    raise
                except Exception as e:
                    logger.error(f"Erro ao carregar teste linha {line_num}: {e}")
                    raise

        logger.info(f"[EvalRunner] Carregados {len(tests)} testes de {file_path}")
        return tests

    async def run_test(self, test_case: TestCase) -> TestResult:
        """
        Executa um único caso de teste.

        Fluxo:
        1. Aplica setup (seed de quota, plan_type, fallback) no DB
        2. Configura mocks no orchestrator (modo mock)
        3. Quota pre-check via QuotaService (código da aplicação) — se seed_quota presente
        4. Executa query via orchestrator (se não bloqueado)
        5. Valida assertivas
        6. Reseta estado (DB + Redis) no finally

        Args:
            test_case: Caso de teste a executar

        Returns:
            TestResult com todas as informações de execução
        """
        # Resolve variáveis no input antes de imprimir header
        resolved_input = self._resolve_variables(test_case.input)

        # Header do teste
        self._print_test_header(test_case, resolved_input)

        # 1. Aplica setup no DB (sync — apenas writes no DB)
        self._apply_test_setup(test_case)

        try:
            # 2. Configura mocks se estiver em modo mock
            tool_call_data = {}
            if self.mode == "mock" and test_case.mock_responses:
                mock_dict = {}
                for tool_name, mock_resp in test_case.mock_responses.items():
                    mock_dict[tool_name] = {
                        "success": mock_resp.success,
                        "data": mock_resp.data,
                        "error": mock_resp.error
                    }
                    if mock_resp.data:
                        tool_call_data[tool_name] = mock_resp.data
                self.orchestrator.set_mock_responses(mock_dict)

            # 3. Quota pre-check: chama o QuotaService (código da aplicação).
            #    O test engine apenas provê o estado (seed_quota); quem decide
            #    bloquear ou não é o QuotaService.
            response = None
            if (
                self.mode == "sandbox"
                and test_case.setup
                and "seed_quota" in test_case.setup
                and self._fixture_context
            ):
                from app.orchestrator.verified_response import VerifiedResponse
                from app.verification.data_provenance import DataProvenance

                workspace_id = self._fixture_context.workspace.id
                quota_svc = self._get_test_quota_service()
                can_proceed, quota_msg = await quota_svc.try_reserve_quota(workspace_id)
                if not can_proceed:
                    # Aplicação bloqueou — usa a mensagem de limite como resposta
                    response = VerifiedResponse(
                        content=quota_msg,
                        provenance=DataProvenance(),
                        tool_calls_made=[],
                        execution_time_ms=1,
                        trace=[],
                    )
                    logger.info(
                        f"[EvalRunner] Quota blocked for test {test_case.id} "
                        f"(workspace {workspace_id})"
                    )

            # 4. Executa query via orchestrator (se não bloqueado pela quota)
            if response is None:
                response = await self.orchestrator.process_query_verified(
                    user=self.test_user,
                    query=resolved_input
                )

            # 4.5 Extrai tool calls (disponível no VerifiedResponse)
            tool_calls_made = response.tool_calls_made

            # 4.6 Extrai tool call data da provenance (para sandbox mode)
            if not tool_call_data:
                tool_call_data = self._extract_tool_data_from_provenance(response)

            # 5. Valida assertivas (deterministicas + LLM judge)
            assertion_results = await self.assertion_engine.check_assertions(
                assertions=test_case.assertions,
                response=response,
                tool_calls_made=tool_calls_made,
                user_input=resolved_input,
                tool_call_data=tool_call_data,
            )

            # 6. Determina se teste passou (todas as assertivas devem passar)
            all_passed = all(ar.passed for ar in assertion_results)

            # 7. Extrai judge verdict se disponível
            judge_verdict = self._extract_judge_verdict(assertion_results)

            # 8. Cria resultado
            result = TestResult(
                test_id=test_case.id,
                category=test_case.category,
                passed=all_passed,
                response_content=response.content,
                assertion_results=assertion_results,
                execution_time_ms=response.execution_time_ms,
                tool_calls_made=tool_calls_made,
                is_verified=response.is_verified,
                confidence_score=response.confidence_score,
                providers_used=response.providers_used,
                judge_verdict=judge_verdict,
                trace=response.trace,
                input_query=resolved_input,
                description=test_case.description,
            )

            # Mostra resultado detalhado
            self._print_test_result(test_case, result, response)

            # Reseta orchestrator para próximo teste (apenas para mock)
            if self.mode == "mock":
                self.orchestrator.reset()

            return result

        except Exception as e:
            logger.error(f"\n❌ ERRO FATAL: {e}\n")
            return TestResult(
                test_id=test_case.id,
                category=test_case.category,
                passed=False,
                response_content="",
                error=str(e)
            )
        finally:
            # Sempre reseta estado do DB e Redis após cada teste
            await self._reset_test_setup(test_case)

    def _print_test_header(self, test_case: TestCase, resolved_input: str) -> None:
        """Imprime cabeçalho formatado do teste"""
        print("\n" + "─" * 80)
        print(f"🧪 TESTE: {test_case.id}")
        print("─" * 80)
        print(f"📝 Descrição: {test_case.description}")
        print(f"📁 Categoria: {test_case.category}")
        print(f"🔧 Modo: {test_case.mode.value}")
        print(f"💬 Input: \"{resolved_input}\"")
        print()

    def _print_test_result(
        self,
        test_case: TestCase,
        result: TestResult,
        response
    ) -> None:
        """Imprime resultado detalhado do teste"""
        # Resposta do modelo
        print("🤖 RESPOSTA DO MODELO:")
        print("  " + response.content.replace("\n", "\n  "))
        print()

        # Metadados
        print("📊 METADADOS:")
        print(f"  ⏱️  Tempo: {result.execution_time_ms}ms")
        print(f"  🔧 Tools: {', '.join(result.tool_calls_made) if result.tool_calls_made else 'Nenhuma'}")
        if result.confidence_score:
            print(f"  📈 Confiança: {result.confidence_score:.2f}")
        if result.providers_used:
            print(f"  🏢 Providers: {', '.join(result.providers_used)}")
        print()

        # Assertivas
        print("✓ ASSERTIVAS:")
        for ar in result.assertion_results:
            status = "✅" if ar.passed else "❌"
            print(f"  {status} {ar.assertion_type}")

            # Mostra expected vs actual para assertivas que falharam
            if not ar.passed:
                print(f"     ├─ Esperado: {self._format_value(ar.expected)}")
                print(f"     ├─ Obtido:   {self._format_value(ar.actual)}")
                print(f"     └─ Razão: {ar.message}")
            else:
                # Para assertivas que passaram, mostra mensagem de sucesso
                if ar.message and ar.message != f"Todas as {len(ar.expected)} strings encontradas" if isinstance(ar.expected, list) else True:
                    print(f"     └─ {ar.message}")

        # Resultado final
        print()
        if result.passed:
            print("✅ RESULTADO: PASSOU")
        else:
            print("❌ RESULTADO: FALHOU")
            failed_count = sum(1 for ar in result.assertion_results if not ar.passed)
            print(f"   {failed_count}/{len(result.assertion_results)} assertivas falharam")

        print("─" * 80)

    def _format_value(self, value) -> str:
        """Formata valor para exibição (trunca se muito longo)"""
        if value is None:
            return "None"

        value_str = str(value)

        # Trunca strings muito longas
        if len(value_str) > 100:
            return value_str[:97] + "..."

        return value_str

    # ── Test setup / teardown ──────────────────────────────────────────────

    def _apply_test_setup(self, test_case: TestCase) -> None:
        """
        Semeia o estado do DB exigido pelo test case antes de executá-lo.

        Responsabilidade exclusiva do test engine: colocar os dados certos
        no lugar certo. Nenhuma lógica de negócio aqui.

        Chaves suportadas em test_case.setup:
          seed_quota   (int)      — valor de queries_used_today a injetar
          plan_type    (str)      — sobrescreve plan_type da subscription
          fallback_whatsapp (str|None) — seta ai_config.fallback_notify_whatsapp
        """
        if self.mode == "mock" or not test_case.setup or not self._fixture_context:
            return

        from app.models.subscription import Subscription, PlanType
        from app.models.ai_config import AIConfig

        workspace_id = self._fixture_context.workspace.id
        setup = test_case.setup

        # Subscription: seed_quota e/ou plan_type
        if "seed_quota" in setup or "plan_type" in setup:
            sub = (
                self.db.query(Subscription)
                .filter(Subscription.workspace_id == workspace_id)
                .first()
            )
            if sub:
                if "seed_quota" in setup:
                    sub.queries_used_today = setup["seed_quota"]
                    # Define last_query_date para hoje para evitar que
                    # _maybe_reset_daily_counter zere o counter recém-semeado
                    sub.last_query_date = datetime.utcnow()
                if "plan_type" in setup:
                    sub.plan_type = setup["plan_type"]
                self.db.commit()

        # AIConfig: fallback_whatsapp
        if "fallback_whatsapp" in setup:
            ai_config = (
                self.db.query(AIConfig)
                .filter(AIConfig.workspace_id == workspace_id)
                .first()
            )
            if not ai_config:
                ai_config = AIConfig(workspace_id=workspace_id, is_enabled=True)
                self.db.add(ai_config)
            ai_config.fallback_notify_whatsapp = setup["fallback_whatsapp"]
            self.db.commit()

    async def _reset_test_setup(self, test_case: TestCase) -> None:
        """
        Reverte o estado do DB e limpa chaves Redis após cada teste.

        Garante isolamento entre testes: o próximo teste sempre começa
        com quota=0 e sem flags Redis residuais.
        """
        if self.mode == "mock" or not test_case.setup or not self._fixture_context:
            return

        from app.models.subscription import Subscription, PlanType
        from app.models.ai_config import AIConfig

        workspace_id = self._fixture_context.workspace.id
        setup = test_case.setup

        # Reset subscription
        if "seed_quota" in setup or "plan_type" in setup:
            sub = (
                self.db.query(Subscription)
                .filter(Subscription.workspace_id == workspace_id)
                .first()
            )
            if sub:
                sub.queries_used_today = 0
                sub.plan_type = PlanType.FREE.value  # restaura plano padrão do fixture
                self.db.commit()

        # Reset AIConfig fallback
        if "fallback_whatsapp" in setup:
            ai_config = (
                self.db.query(AIConfig)
                .filter(AIConfig.workspace_id == workspace_id)
                .first()
            )
            if ai_config:
                ai_config.fallback_notify_whatsapp = None
                self.db.commit()

        # Limpa Redis limit_exceeded flag para este workspace
        try:
            redis_client = self._get_or_create_redis()
            await redis_client.delete(f"limit_exceeded:{workspace_id}")
        except Exception as e:
            logger.warning(f"[EvalRunner] Could not clear Redis quota flag: {e}")

    def _get_or_create_redis(self):
        """
        Retorna cliente Redis único do EvalRunner (owner: cleanup()).

        Evita múltiplos clients para quota pre-check e reset de estado,
        reduzindo risco de conexões penduradas no encerramento do loop.
        """
        if self._redis is None:
            import redis.asyncio as aioredis
            from app.core.config import settings
            self._redis = aioredis.from_url(
                settings.REDIS_URL, encoding="utf-8", decode_responses=True
            )
        return self._redis

    def _get_test_quota_service(self):
        """
        Retorna QuotaService usando a DB session e o Redis OWNED pelo runner.

        Isso evita usar o Redis global compartilhado do QuotaService no contexto
        de eval CLI, garantindo cleanup determinístico no final.
        """
        from app.services.quota_service import get_quota_service
        return get_quota_service(self.db, redis_client=self._get_or_create_redis())

    async def run_all(
        self,
        file_path: str,
        existing_user_email: Optional[str] = None,
    ) -> EvalRunSummary:
        """
        Executa todos os testes de um arquivo.

        Flow:
        1. Load suite manifest (.suite.yaml)
        2. Validate prerequisites (fail-fast)
        3. Provision user (ephemeral or existing)
        4. Run tests
        5. Teardown (skipped for existing users)

        Args:
            file_path: Caminho para arquivo JSONL com testes
            existing_user_email: Email of an existing user to use (optional).

        Returns:
            EvalRunSummary com estatísticas da execução
        """
        # Carrega testes
        tests = self.load_tests(file_path)

        if not tests:
            logger.warning(f"[EvalRunner] Nenhum teste encontrado em {file_path}")
            return self._create_empty_summary()

        # Setup fixture for this suite
        self._setup_fixture(file_path, existing_user_email)

        try:
            # Executa cada teste
            results = []
            for test in tests:
                result = await self.run_test(test)
                results.append(result)

            # Gera sumário
            summary = self._create_summary(results, test_files=[file_path])

            # Imprime sumário formatado
            self._print_summary(summary, results)

            # Salva resultados detalhados com timestamp
            detailed_path = self.save_detailed_results(summary, results)
            print(f"📄 Resultados detalhados: {detailed_path}")

            return summary
        finally:
            # Teardown fixture (always, even on error).
            # Full resource cleanup (HTTP clients, Redis) happens in cleanup(),
            # called by the caller after run_all() returns.
            self._teardown_fixture()

    def _print_summary(self, summary: EvalRunSummary, results: List[TestResult]) -> None:
        """Imprime sumário formatado da execução"""
        print("\n" + "═" * 80)
        print("  📊 RESUMO DA EXECUÇÃO")
        print("═" * 80)

        # Estatísticas gerais
        print(f"\n📈 ESTATÍSTICAS:")
        print(f"  Total de testes:  {summary.total_tests}")
        print(f"  ✅ Passaram:      {summary.passed_tests}")
        print(f"  ❌ Falharam:      {summary.failed_tests}")

        # Taxa de sucesso com indicador visual
        pass_percentage = summary.pass_rate * 100
        if pass_percentage == 100:
            status = "🎉 PERFEITO!"
        elif pass_percentage >= 95:
            status = "✅ EXCELENTE"
        elif pass_percentage >= 80:
            status = "⚠️  BOM"
        else:
            status = "❌ PRECISA MELHORAR"

        print(f"  📊 Taxa de sucesso: {pass_percentage:.1f}% {status}")

        # Métricas de qualidade
        if summary.avg_confidence > 0:
            print(f"\n📊 QUALIDADE:")
            print(f"  Confiança média: {summary.avg_confidence:.2f}")
            print(f"  Tempo médio:     {summary.avg_execution_ms}ms")

        # Lista testes que falharam com detalhes
        if summary.failed_test_ids:
            print(f"\n❌ TESTES QUE FALHARAM ({len(summary.failed_test_ids)}):")
            for test_id in summary.failed_test_ids:
                # Encontra o resultado do teste
                test_result = next((r for r in results if r.test_id == test_id), None)
                if test_result:
                    failed_assertions = [ar for ar in test_result.assertion_results if not ar.passed]
                    assertions_str = ", ".join([ar.assertion_type for ar in failed_assertions])
                    print(f"  • {test_id}")
                    print(f"    └─ Falhou em: {assertions_str}")

        # Metadados
        if summary.commit_hash:
            print(f"\n🔖 METADADOS:")
            print(f"  Git commit: {summary.commit_hash}")
            print(f"  Modo: {summary.mode}")

        print("\n" + "═" * 80 + "\n")

    async def run_multiple_files(
        self,
        file_paths: List[str],
        existing_user_email: Optional[str] = None,
    ) -> EvalRunSummary:
        """
        Executa testes de múltiplos arquivos.

        Each file gets its own fixture (different suites may have
        different prerequisites).

        Args:
            file_paths: Lista de caminhos para arquivos JSONL
            existing_user_email: Email of an existing user to use (optional).

        Returns:
            EvalRunSummary agregado de todos os arquivos
        """
        all_results = []

        for file_path in file_paths:
            # Setup fixture for this suite
            self._setup_fixture(file_path, existing_user_email)

            try:
                tests = self.load_tests(file_path)
                for test in tests:
                    result = await self.run_test(test)
                    all_results.append(result)
            finally:
                # Teardown fixture before next suite
                self._teardown_fixture()

        summary = self._create_summary(all_results, test_files=file_paths)

        return summary

    def _create_summary(self, results: List[TestResult], test_files: List[str] = None) -> EvalRunSummary:
        """
        Cria sumário de execução a partir dos resultados.

        Args:
            results: Lista de resultados de testes
            test_files: Lista de arquivos que foram executados

        Returns:
            EvalRunSummary com estatísticas agregadas
        """
        total = len(results)
        passed = sum(1 for r in results if r.passed)
        failed = total - passed
        pass_rate = passed / total if total > 0 else 0.0

        # Calcula médias
        confidences = [r.confidence_score for r in results if r.confidence_score is not None]
        avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0

        execution_times = [r.execution_time_ms for r in results]
        avg_execution_ms = int(sum(execution_times) / len(execution_times)) if execution_times else 0

        # Lista de testes que falharam
        failed_test_ids = [r.test_id for r in results if not r.passed]

        # Obtém commit hash (se disponível)
        commit_hash = self._get_git_commit()

        # Cria sumário
        run_id = datetime.now().isoformat()
        return EvalRunSummary(
            run_id=run_id,
            timestamp=run_id,
            mode=self.mode,
            total_tests=total,
            passed_tests=passed,
            failed_tests=failed,
            pass_rate=pass_rate,
            avg_confidence=avg_confidence,
            avg_execution_ms=avg_execution_ms,
            failed_test_ids=failed_test_ids,
            commit_hash=commit_hash,
            test_files=test_files or []
        )

    def _create_empty_summary(self) -> EvalRunSummary:
        """Cria sumário vazio quando não há testes"""
        run_id = datetime.now().isoformat()
        return EvalRunSummary(
            run_id=run_id,
            timestamp=run_id,
            mode=self.mode,
            total_tests=0,
            passed_tests=0,
            failed_tests=0,
            pass_rate=0.0
        )

    def _get_git_commit(self) -> Optional[str]:
        """
        Obtém hash do commit atual do git.

        Returns:
            Hash do commit ou None se não for repositório git
        """
        try:
            result = subprocess.run(
                ["git", "rev-parse", "--short", "HEAD"],
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                return result.stdout.strip()
        except Exception:
            pass
        return None

    def save_detailed_results(
        self, summary: EvalRunSummary, results: List[TestResult]
    ) -> str:
        """
        Salva resultados detalhados por execução com timestamp no nome do arquivo.

        Inclui metadados, sumário, e cada teste com trace completo e assertivas.

        Args:
            summary: Sumário da execução
            results: Lista de resultados individuais

        Returns:
            Caminho do arquivo salvo
        """
        timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        
        # Determina o prefixo baseado nas suítes executadas
        prefix = "run"
        if summary.test_files:
            if len(summary.test_files) == 1:
                # Usa o nome base do arquivo (ex: 'core' de 'evals/suites/core.jsonl')
                prefix = Path(summary.test_files[0]).stem
            else:
                prefix = "multiple"
        
        filename = f"{prefix}_{timestamp}.json"
        output_path = Path("evals/results") / filename
        output_path.parent.mkdir(parents=True, exist_ok=True)

        from app.prompts import get_prompt_registry

        detailed = {
            "metadata": {
                "run_id": summary.run_id,
                "timestamp": summary.timestamp,
                "mode": summary.mode,
                "commit": summary.commit_hash,
                "user": self._get_user_info(),
                "agent_model": self._get_agent_model(),
                "eval_judge_model": self._get_judge_model(),
                "prompt_versions": get_prompt_registry().get_all_version_info(),
            },
            "summary": summary.to_dict(),
            "tests": [r.to_dict() for r in results],
        }

        # Salva o arquivo detalhado original
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(detailed, f, indent=2, ensure_ascii=False)

        # Salva uma cópia como 'latest.json' contendo os resultados COMPLETOS para o viewer
        latest_path = Path("evals/results") / "latest.json"
        with open(latest_path, "w", encoding="utf-8") as f:
            json.dump(detailed, f, indent=2, ensure_ascii=False)

        logger.info(f"[EvalRunner] Resultados salvos em {output_path} e {latest_path}")
        return str(output_path)

    def _get_judge_model(self) -> Optional[str]:
        """Retorna o modelo do LLM Judge configurado."""
        if self.llm_judge and hasattr(self.llm_judge, 'default_model'):
            return self.llm_judge.default_model
        return None

    def _get_agent_model(self) -> Optional[str]:
        """Retorna o modelo do agente/system configurado."""
        if self.mode == "mock":
            return "mock-orchestrator"

        # Em modo sandbox, tenta extrair do orchestrator real
        if hasattr(self.orchestrator, 'llm') and hasattr(self.orchestrator.llm, 'model'):
            return self.orchestrator.llm.model

        return None

    def _get_user_info(self) -> Dict[str, Any]:
        """Retorna informações do usuário de teste e suas credenciais."""
        if self.mode == "mock":
            return {"email": "mock-user@test.com", "credentials": ["mock-all"]}

        if not self.test_user:
            return {"email": "none", "credentials": []}

        # Use fixture context if available (avoids extra DB query)
        if self._fixture_context:
            return {
                "email": self.test_user.email,
                "id": self.test_user.id,
                "credentials": self._fixture_context.created_credentials,
            }

        return {
            "email": self.test_user.email,
            "id": self.test_user.id,
            "credentials": [],
        }

    def save_summary(self, summary: EvalRunSummary, output_path: str) -> None:
        """
        Salva sumário em arquivo JSON.

        Args:
            summary: Sumário a salvar
            output_path: Caminho do arquivo de saída
        """
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(summary.to_dict(), f, indent=2, ensure_ascii=False)

        logger.info(f"[EvalRunner] Sumário salvo em {output_path}")

    def append_to_history(self, summary: EvalRunSummary, history_path: str) -> None:
        """
        Adiciona sumário ao histórico de execuções (JSONL).

        Args:
            summary: Sumário a adicionar
            history_path: Caminho do arquivo de histórico
        """
        history_file = Path(history_path)
        history_file.parent.mkdir(parents=True, exist_ok=True)

        with open(history_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(summary.to_dict(), ensure_ascii=False) + "\n")

        logger.info(f"[EvalRunner] Adicionado ao histórico: {history_path}")

    def _resolve_variables(self, text: str) -> str:
        """
        Substitui {{run_id}} no input do teste para garantir
        unicidade entre execuções da suite.
        """
        return re.sub(r"\{\{run_id\}\}", self._run_id, text)

    def _extract_tool_data_from_provenance(self, response) -> Dict[str, Any]:
        """
        Extrai dados brutos das tool calls a partir da provenance da resposta.

        Usado em sandbox mode onde os dados vêm de APIs reais.
        """
        tool_data = {}
        if hasattr(response, 'provenance') and response.provenance:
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

    @staticmethod
    def _extract_judge_verdict(assertion_results) -> Optional[Dict[str, Any]]:
        """
        Extrai o verdict do judge dos resultados das assertivas.

        Returns:
            Dict com resultados do judge ou None
        """
        judge_results = [
            ar for ar in assertion_results
            if ar.assertion_type.startswith("judge_") or ar.assertion_type == "llm_judge"
        ]
        if not judge_results:
            return None

        return {
            "criteria": {
                ar.assertion_type: {
                    "passed": ar.passed,
                    "message": ar.message,
                }
                for ar in judge_results
            },
            "all_passed": all(ar.passed for ar in judge_results),
        }
