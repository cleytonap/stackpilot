"""
Verified Response - Estrutura de resposta com metadados de verificação

Este módulo define a estrutura de resposta enriquecida que inclui:
- Conteúdo da resposta
- Proveniência dos dados (de onde veio cada informação)
- Score de confiança
- Badges para UI
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.verification.data_provenance import DataProvenance


@dataclass
class VerifiedResponse:
    """
    Resposta verificada com metadados de confiabilidade.
    
    Esta é a estrutura que o frontend recebe, permitindo
    mostrar ao usuário de onde os dados vieram.
    """
    
    # Conteúdo principal
    content: str
    
    # Metadados de verificação
    provenance: DataProvenance
    confidence_score: float = 1.0
    
    # Para a UI
    is_verified: bool = True
    warnings: List[str] = field(default_factory=list)
    
    # Tracking
    providers_used: List[str] = field(default_factory=list)
    tool_calls_made: List[str] = field(default_factory=list)
    execution_time_ms: int = 0
    is_failed: bool = False

    # Execution trace (user_query → tool_calls → assistant_response)
    trace: List[Dict[str, Any]] = field(default_factory=list)

    # Token / cost / loop metadata (from LoopResult)
    input_tokens: int = 0
    output_tokens: int = 0
    total_cost_usd: float = 0.0
    llm_calls_count: int = 0
    rounds_executed: int = 0
    terminated_reason: str = "natural"
    model: Optional[str] = None
    llm_provider: Optional[str] = None
    provider_metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Serializa para resposta da API"""
        return {
            "content": self.content,
            "verification": {
                "is_verified": self.is_verified,
                "confidence_score": self.confidence_score,
                "warnings": self.warnings,
                "providers_used": self.providers_used,
            },
            "provenance": self.provenance.get_ui_summary(),
            "metadata": {
                "tool_calls": self.tool_calls_made,
                "execution_time_ms": self.execution_time_ms,
                "is_failed": self.is_failed,
            }
        }
    
    def get_content_with_badges(self) -> str:
        """
        Retorna conteúdo com badges de fonte inline.
        
        Útil para respostas em texto que precisam indicar fontes.
        """
        badges = self.provenance.get_ui_summary().get("badges", [])
        
        if not badges:
            return self.content
        
        badge_text = " | ".join(b["label"] for b in badges)
        
        # Adiciona warning se necessário
        if self.warnings:
            badge_text += f" | ⚠️ {self.warnings[0]}"
        
        return f"{self.content}\n\n---\n📊 Fonte: {badge_text}"


def create_verified_response(
    content: str,
    provenance: DataProvenance,
    tool_calls: List[str] = None,
    execution_time_ms: int = 0,
    trace: List[Dict[str, Any]] = None,
    is_failed: bool = False,
    # Token / cost / loop metadata (from LoopResult)
    input_tokens: int = 0,
    output_tokens: int = 0,
    total_cost_usd: float = 0.0,
    llm_calls_count: int = 0,
    rounds_executed: int = 0,
    terminated_reason: str = "natural",
    model: Optional[str] = None,
    llm_provider: Optional[str] = None,
    provider_metadata: Dict[str, Any] = None,
) -> VerifiedResponse:
    """
    Factory function para criar VerifiedResponse com validações.
    """
    confidence = provenance.get_confidence_score()
    is_verified = not provenance.has_unverified_data()

    warnings = []
    if not is_verified:
        warnings.append("Algumas informações são estimativas do assistente")
    if confidence < 0.8:
        warnings.append("Confiança reduzida - verifique os dados")

    return VerifiedResponse(
        content=content,
        provenance=provenance,
        confidence_score=confidence,
        is_verified=is_verified,
        warnings=warnings,
        providers_used=provenance.get_providers_used(),
        tool_calls_made=tool_calls or [],
        execution_time_ms=execution_time_ms,
        is_failed=is_failed,
        trace=trace or [],
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_cost_usd=total_cost_usd,
        llm_calls_count=llm_calls_count,
        rounds_executed=rounds_executed,
        terminated_reason=terminated_reason,
        model=model,
        llm_provider=llm_provider,
        provider_metadata=provider_metadata or {},
    )
