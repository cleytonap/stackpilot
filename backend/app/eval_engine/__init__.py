"""
Sistema de avaliação (Eval System) - Fase 1 + LLM Judge + Fixture System

Este módulo implementa o sistema de testes de avaliação para validar
a qualidade das respostas do LLM.

Componentes principais:
- TestCase: Estrutura de casos de teste
- MockOrchestrator: Orquestrador mockado para testes sem API
- AssertionEngine: Motor de validação de assertivas (determinísticas + LLM judge)
- LLMJudge: Avaliador semântico usando LLM (fidelidade, completude, alucinação)
- EvalRunner: Executor principal de testes
- SuiteManifest: Parser de .suite.yaml (prerequisites)
- PrerequisiteChecker: Validação fail-fast de prerequisites
- FixtureManager: Provisioning de usuário efêmero

Uso básico:
    from app.eval_engine import EvalRunner

    # Usuário efêmero (default)
    runner = EvalRunner(mode="sandbox")
    summary = await runner.run_all("evals/suites/core_sandbox.jsonl")

    # Usuário existente (--user CLI ou user: no YAML)
    summary = await runner.run_all(
        "evals/suites/asaas_only.jsonl",
        existing_user_email="user@example.com"
    )
    print(f"Pass rate: {summary.pass_rate * 100}%")
"""

from app.eval_engine.test_case import (
    TestCase,
    TestResult,
    EvalRunSummary,
    Assertions,
    TestMode,
    TraceStep,
)
from app.eval_engine.mock_orchestrator import MockOrchestrator, MockUser
from app.eval_engine.assertions import AssertionEngine
from app.eval_engine.llm_judge import LLMJudge, JudgeVerdict, JudgeCriteria
from app.eval_engine.suite_manifest import SuiteManifest
from app.eval_engine.prerequisite_checker import PrerequisiteChecker, PrerequisiteError
from app.eval_engine.fixture_manager import FixtureManager, FixtureContext
from app.eval_engine.eval_runner import EvalRunner

__all__ = [
    "TestCase",
    "TestResult",
    "EvalRunSummary",
    "Assertions",
    "TestMode",
    "TraceStep",
    "MockOrchestrator",
    "MockUser",
    "AssertionEngine",
    "LLMJudge",
    "JudgeVerdict",
    "JudgeCriteria",
    "SuiteManifest",
    "PrerequisiteChecker",
    "PrerequisiteError",
    "FixtureManager",
    "FixtureContext",
    "EvalRunner",
]
