"""
Response Verifier - Verifica se respostas estão "grounded" em dados reais

Implementa verificação com LLM secundário para detectar:
- Afirmações não suportadas pelos dados
- Números inventados
- Interpretações incorretas
"""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
import json
import logging

from app.llm.base import BaseLLMProvider, LLMMessage

logger = logging.getLogger(__name__)


class VerificationStatus(Enum):
    """Status da verificação"""
    VERIFIED = "verified"           # Totalmente verificado
    PARTIALLY_VERIFIED = "partial"  # Alguns dados não verificados
    UNVERIFIED = "unverified"       # Não foi possível verificar
    FAILED = "failed"               # Verificação encontrou problemas


@dataclass
class ClaimVerification:
    """Resultado da verificação de uma afirmação específica"""
    claim: str                      # A afirmação feita
    is_supported: bool              # Se está suportada pelos dados
    supporting_data: Optional[str]  # Dado que suporta (se houver)
    confidence: float               # Confiança na verificação (0-1)
    issue: Optional[str] = None     # Descrição do problema (se houver)


@dataclass
class VerificationResult:
    """Resultado completo da verificação de uma resposta"""
    status: VerificationStatus
    claims: List[ClaimVerification]
    overall_score: float            # 0-1, quanto da resposta está verificada
    issues_found: List[str]         # Lista de problemas encontrados
    suggestions: List[str]          # Sugestões de melhoria
    verification_time_ms: int
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status.value,
            "overall_score": self.overall_score,
            "issues_found": self.issues_found,
            "suggestions": self.suggestions,
            "claims_verified": len([c for c in self.claims if c.is_supported]),
            "claims_total": len(self.claims),
            "verification_time_ms": self.verification_time_ms,
        }
    
    def should_block_response(self) -> bool:
        """Retorna True se a resposta deve ser bloqueada/modificada"""
        return self.overall_score < 0.5 or self.status == VerificationStatus.FAILED


class ResponseVerifier:
    """
    Verificador de respostas usando LLM secundário.
    
    Compara a resposta gerada com os dados brutos das APIs
    para detectar alucinações ou interpretações incorretas.
    
    Uso:
        verifier = ResponseVerifier(llm_provider)
        
        result = await verifier.verify(
            response="Seu saldo é R$ 1.500,00 e você teve 10 vendas hoje",
            raw_api_data={
                "asaas_get_balance": {"balance": 1500.00},
                "asaas_list_payments": {"totalCount": 8}  # Discrepância!
            }
        )
        
        if result.should_block_response():
            # Modificar ou reprocessar resposta
    """
    
    # Verification prompt loaded from YAML via Prompt Registry.
    # See app/prompts/templates/verification.yaml for prompt definition and version history.

    def __init__(self, llm_provider: BaseLLMProvider):
        self.llm = llm_provider
    
    async def verify(
        self,
        response: str,
        raw_api_data: Dict[str, Any],
        strict_mode: bool = False
    ) -> VerificationResult:
        """
        Verifica se a resposta está grounded nos dados da API.
        
        Args:
            response: Resposta gerada pelo LLM principal
            raw_api_data: Dados brutos retornados pelas APIs
            strict_mode: Se True, falha em qualquer discrepância
            
        Returns:
            VerificationResult com detalhes da verificação
        """
        import time
        start_time = time.time()
        
        try:
            # Formata dados para o prompt
            api_data_str = json.dumps(raw_api_data, indent=2, ensure_ascii=False)
            
            from app.prompts import get_prompt_registry
            prompt = get_prompt_registry().render(
                "verification",
                api_data=api_data_str,
                response=response,
            )
            
            # Chama LLM para verificação
            messages = [
                LLMMessage(role="user", content=prompt)
            ]
            
            llm_response = await self.llm.generate(
                messages=messages,
                temperature=0.1,  # Baixa temperatura para consistência
                max_tokens=1500
            )
            
            # Parse resultado
            result = self._parse_verification_result(
                llm_response.content,
                strict_mode
            )
            
            result.verification_time_ms = int((time.time() - start_time) * 1000)
            return result
            
        except Exception as e:
            logger.error(f"Verification failed: {e}")
            return VerificationResult(
                status=VerificationStatus.UNVERIFIED,
                claims=[],
                overall_score=0.0,
                issues_found=[f"Verification error: {str(e)}"],
                suggestions=["Reprocessar a consulta"],
                verification_time_ms=int((time.time() - start_time) * 1000)
            )
    
    def _parse_verification_result(
        self,
        llm_output: str,
        strict_mode: bool
    ) -> VerificationResult:
        """Parse a resposta do LLM verificador"""
        try:
            # Extrai JSON da resposta
            json_str = llm_output
            if "```json" in json_str:
                json_str = json_str.split("```json")[1].split("```")[0]
            elif "```" in json_str:
                json_str = json_str.split("```")[1].split("```")[0]
            
            data = json.loads(json_str.strip())
            
            # Converte claims
            claims = []
            for claim_data in data.get("claims", []):
                claims.append(ClaimVerification(
                    claim=claim_data.get("claim", ""),
                    is_supported=claim_data.get("is_supported", False),
                    supporting_data=claim_data.get("supporting_data"),
                    confidence=claim_data.get("confidence", 0.0),
                    issue=claim_data.get("issue")
                ))
            
            # Calcula score
            if claims:
                supported = sum(1 for c in claims if c.is_supported)
                overall_score = supported / len(claims)
            else:
                overall_score = 0.0
            
            # Determina status
            assessment = data.get("overall_assessment", "unverified")
            status_map = {
                "verified": VerificationStatus.VERIFIED,
                "partial": VerificationStatus.PARTIALLY_VERIFIED,
                "unverified": VerificationStatus.UNVERIFIED,
                "failed": VerificationStatus.FAILED,
            }
            status = status_map.get(assessment, VerificationStatus.UNVERIFIED)
            
            # Em modo estrito, falha parciais
            if strict_mode and status == VerificationStatus.PARTIALLY_VERIFIED:
                status = VerificationStatus.FAILED
            
            return VerificationResult(
                status=status,
                claims=claims,
                overall_score=overall_score,
                issues_found=data.get("issues", []),
                suggestions=data.get("suggestions", []),
                verification_time_ms=0
            )
            
        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse verification JSON: {e}")
            return VerificationResult(
                status=VerificationStatus.UNVERIFIED,
                claims=[],
                overall_score=0.0,
                issues_found=["Failed to parse verification result"],
                suggestions=[],
                verification_time_ms=0
            )
    
    async def quick_check(
        self,
        response: str,
        raw_api_data: Dict[str, Any]
    ) -> bool:
        """
        Verificação rápida sem detalhes.
        
        Útil para validação em tempo real sem overhead.
        
        Returns:
            True se a resposta parece OK, False se há problemas
        """
        # Verificação heurística rápida sem chamar LLM
        
        # 1. Extrai números da resposta
        import re
        numbers_in_response = set(re.findall(r'[\d.,]+', response))
        
        # 2. Extrai números dos dados da API
        api_numbers = set()
        self._extract_numbers(raw_api_data, api_numbers)
        
        # 3. Verifica se números grandes estão nos dados
        for num_str in numbers_in_response:
            try:
                num = float(num_str.replace('.', '').replace(',', '.'))
                if num > 100:  # Ignora números pequenos
                    # Verifica se está aproximadamente nos dados da API
                    found = any(
                        abs(api_num - num) < 0.01 or abs(api_num - num) / max(api_num, 1) < 0.01
                        for api_num in api_numbers
                    )
                    if not found:
                        logger.warning(f"Number {num} in response not found in API data")
                        return False
            except ValueError:
                continue
        
        return True
    
    def _extract_numbers(self, data: Any, numbers: set) -> None:
        """Extrai recursivamente números de uma estrutura de dados"""
        if isinstance(data, (int, float)):
            numbers.add(data)
        elif isinstance(data, dict):
            for value in data.values():
                self._extract_numbers(value, numbers)
        elif isinstance(data, list):
            for item in data:
                self._extract_numbers(item, numbers)
