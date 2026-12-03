"""
Verification System - Garante confiabilidade das respostas do StackPilot

Este módulo implementa um sistema de verificação em 3 camadas:

1. DataProvenance - Rastreamento de origem dos dados
2. ResponseVerifier - Verificação de grounding (LLM secundário)
3. EvalSets - Testes automatizados de qualidade

Baseado em melhores práticas de AI Safety e recomendações de Andrew Ng.
"""

from .data_provenance import DataProvenance, DataSource, SourceType
from .response_verifier import ResponseVerifier, VerificationResult

__all__ = [
    "DataProvenance",
    "DataSource",
    "SourceType",
    "ResponseVerifier",
    "VerificationResult",
]
