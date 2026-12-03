#!/usr/bin/env python3
"""
Script CLI para executar testes de avaliação.

Uso:
    # Executar testes core
    python run_evals.py

    # Executar arquivo específico
    python run_evals.py --file evals/payments.jsonl

    # Executar múltiplos arquivos
    python run_evals.py --file evals/suites/core.jsonl --file evals/suites/payments.jsonl

    # Usar usuário existente (em vez de efêmero)
    python run_evals.py --file evals/suites/asaas_only.jsonl --user user@example.com

    # Salvar histórico
    python run_evals.py --track-history

    # Falhar se pass rate < 95%
    python run_evals.py --fail-under 0.95
"""

import asyncio
import sys
import argparse
import logging
from pathlib import Path
from dotenv import load_dotenv

# Carrega variáveis do arquivo .env
load_dotenv()

# Adiciona o diretório backend ao PYTHONPATH
sys.path.insert(0, str(Path(__file__).parent))

from app.eval_engine import EvalRunner
from app.eval_engine.prerequisite_checker import PrerequisiteError


def setup_logging(verbose: bool = False):
    """Configura logging"""
    if verbose:
        # Modo verbose: mostra logs detalhados
        level = logging.DEBUG
        format_str = "%(levelname)s - %(name)s - %(message)s"
    else:
        # Modo normal: apenas erros e warnings
        level = logging.WARNING
        format_str = "%(levelname)s - %(message)s"

    logging.basicConfig(
        level=level,
        format=format_str
    )


def print_banner():
    """Imprime banner do sistema de avaliação"""
    print("\n" + "=" * 70)
    print("  📊 STACKPILOT EVAL SYSTEM - Fase 1")
    print("=" * 70 + "\n")




async def main():
    """Função principal do CLI"""
    parser = argparse.ArgumentParser(
        description="Executor de testes de avaliação do StackPilot"
    )

    # Argumentos
    parser.add_argument(
        "--file",
        "-f",
        action="append",
        help="Arquivo JSONL com testes (pode usar múltiplas vezes)"
    )

    parser.add_argument(
        "--mode",
        "-m",
        choices=["mock", "sandbox"],
        default="sandbox",
        help="Modo de execução (padrão: sandbox)"
    )

    parser.add_argument(
        "--track-history",
        action="store_true",
        help="Salvar resultado no histórico (evals/results/history.jsonl)"
    )

    parser.add_argument(
        "--fail-under",
        type=float,
        help="Falha se pass rate for menor que este valor (0.0-1.0)"
    )

    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Modo verbose (mais logs)"
    )

    parser.add_argument(
        "--user",
        "-u",
        help="Use an existing user (by email) instead of creating an ephemeral one"
    )

    parser.add_argument(
        "--category",
        "-c",
        help="Executar apenas testes de uma categoria específica (ex: core, payments)"
    )

    parser.add_argument(
        "--prompt-version",
        help="Override prompt version (format: prompt_name:version, e.g., agent_system:v1)"
    )

    args = parser.parse_args()

    # Setup
    setup_logging(args.verbose)
    print_banner()

    # Determina quais arquivos executar
    if args.file:
        test_files = args.file
    else:
        # Por padrão, executa core.jsonl na pasta suites
        test_files = ["evals/suites/core.jsonl"]

    print(f"📂 Arquivos de teste: {', '.join(test_files)}")
    print(f"🔧 Modo: {args.mode}")
    if args.user:
        print(f"👤 Usuário: {args.user}")

    # Apply prompt version override if specified
    if args.prompt_version:
        from app.prompts import get_prompt_registry
        try:
            name, version = args.prompt_version.split(":")
            registry = get_prompt_registry()
            prompt_def = registry.get(name)
            prompt_def.current_version = version
            # Validate the version exists
            prompt_def.get_current()
            print(f"📝 Prompt override: {name} -> {version}")
        except ValueError:
            print("❌ Formato inválido para --prompt-version. Use: prompt_name:version")
            sys.exit(1)
        except KeyError as e:
            print(f"❌ {e}")
            sys.exit(1)

    print()

    # Cria runner
    runner = EvalRunner(mode=args.mode)

    # Executa testes
    try:
        if len(test_files) == 1:
            summary = await runner.run_all(
                test_files[0], existing_user_email=args.user
            )
        else:
            summary = await runner.run_multiple_files(
                test_files, existing_user_email=args.user
            )

        # Salva resultado latest (Agora feito automaticamente pelo EvalRunner com dados completos)
        results_dir = Path("evals/results")
        results_dir.mkdir(parents=True, exist_ok=True)

        # Salva histórico se solicitado
        if args.track_history:
            runner.append_to_history(summary, str(results_dir / "history.jsonl"))
            print(f"📝 Histórico atualizado: {results_dir / 'history.jsonl'}")

        print()  # Linha em branco

        # Verifica threshold se especificado
        if args.fail_under is not None:
            if summary.pass_rate < args.fail_under:
                print(f"❌ FALHA: Pass rate ({summary.pass_rate:.1%}) "
                      f"abaixo do mínimo ({args.fail_under:.1%})")
                sys.exit(1)
            else:
                print(f"✅ Pass rate ({summary.pass_rate:.1%}) "
                      f"atende ao mínimo ({args.fail_under:.1%})")

        # Exit code baseado em sucesso
        if summary.failed_tests > 0:
            sys.exit(1)
        else:
            print("✨ Todos os testes passaram!")
            sys.exit(0)

    except PrerequisiteError as e:
        print(f"\n❌ {e}")
        sys.exit(78)  # TAP skip convention

    except FileNotFoundError as e:
        print(f"❌ Erro: {e}")
        print("\nVerifique se os arquivos de teste existem.")
        sys.exit(1)

    except Exception as e:
        print(f"❌ Erro inesperado: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)

    finally:
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
