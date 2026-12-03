"""
Data Provenance - Rastreamento de origem dos dados

Este módulo garante que cada dado apresentado ao usuário tenha
uma fonte clara e verificável, eliminando alucinações.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
import json
import hashlib


class SourceType(Enum):
    """Tipos de fonte de dados"""
    API_RESPONSE = "api_response"      # Dados diretos de API externa
    API_CALCULATED = "api_calculated"  # Cálculo baseado em dados de API
    USER_INPUT = "user_input"          # Fornecido pelo usuário
    SYSTEM_GENERATED = "system_generated"  # Gerado pelo sistema (ex: timestamps)
    LLM_INFERENCE = "llm_inference"    # Inferência do LLM (DEVE SER FLAGADO)
    CACHED = "cached"                  # Dados em cache


@dataclass
class DataSource:
    """
    Representa a fonte de um dado específico.
    
    Cada pedaço de informação na resposta deve ter um DataSource associado.
    """
    source_type: SourceType
    provider: str                      # Nome do provedor (ex: "asaas", "mercadopago")
    action: str                        # Ação que gerou o dado (ex: "get_balance")
    timestamp: datetime                # Quando o dado foi obtido
    raw_data: Optional[Dict] = None    # Dado bruto da API (para auditoria)
    confidence: float = 1.0            # 1.0 = certo, <1.0 = incerto
    success: bool = True               # False se a chamada à API falhou

    # Para rastreabilidade
    request_id: Optional[str] = None   # ID da requisição à API
    cache_key: Optional[str] = None    # Se veio do cache
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_type": self.source_type.value,
            "provider": self.provider,
            "action": self.action,
            "timestamp": self.timestamp.isoformat(),
            "confidence": self.confidence,
            "request_id": self.request_id,
        }
    
    def get_badge(self) -> str:
        """Retorna badge para exibição na UI"""
        badges = {
            SourceType.API_RESPONSE: f"📊 Dados do {self.provider.title()}",
            SourceType.API_CALCULATED: f"🧮 Calculado ({self.provider.title()})",
            SourceType.USER_INPUT: "👤 Informado por você",
            SourceType.SYSTEM_GENERATED: "⚙️ Sistema",
            SourceType.LLM_INFERENCE: "⚠️ Estimativa do assistente",
            SourceType.CACHED: f"💾 Cache ({self.provider.title()})",
        }
        return badges.get(self.source_type, "❓ Origem desconhecida")


@dataclass 
class DataProvenance:
    """
    Container para rastrear proveniência de todos os dados em uma resposta.
    
    Uso:
        provenance = DataProvenance()
        
        # Registra dado da API
        provenance.add_from_api(
            provider="asaas",
            action="get_balance", 
            data={"balance": 1500.00},
            request_id="req_123"
        )
        
        # Na resposta final
        response = {
            "content": "Seu saldo é R$ 1.500,00",
            "provenance": provenance.to_dict()
        }
    """
    
    sources: List[DataSource] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.utcnow)
    
    # Hash para verificar integridade
    _data_hash: Optional[str] = None
    
    def add_from_api(
        self,
        provider: str,
        action: str,
        data: Dict[str, Any],
        request_id: Optional[str] = None
    ) -> DataSource:
        """
        Registra dados vindos diretamente de uma API.
        
        Este é o caso mais confiável - dados verificáveis.
        """
        source = DataSource(
            source_type=SourceType.API_RESPONSE,
            provider=provider,
            action=action,
            timestamp=datetime.utcnow(),
            raw_data=data,
            confidence=1.0,
            request_id=request_id
        )
        self.sources.append(source)
        self._update_hash(data)
        return source
    
    def add_calculated(
        self,
        provider: str,
        action: str,
        calculation: str,
        result: Any,
        base_sources: List[DataSource]
    ) -> DataSource:
        """
        Registra dado calculado a partir de dados de API.
        
        Ex: Total de vendas = soma de várias transações
        """
        source = DataSource(
            source_type=SourceType.API_CALCULATED,
            provider=provider,
            action=action,
            timestamp=datetime.utcnow(),
            raw_data={"calculation": calculation, "result": result},
            confidence=0.95,  # Ligeiramente menor pois envolve processamento
        )
        self.sources.append(source)
        return source
    
    def add_llm_inference(
        self,
        inference: str,
        confidence: float = 0.5
    ) -> DataSource:
        """
        Registra inferência do LLM que NÃO é baseada em dados de API.
        
        IMPORTANTE: Estas devem ser claramente marcadas na UI!
        """
        source = DataSource(
            source_type=SourceType.LLM_INFERENCE,
            provider="llm",
            action="inference",
            timestamp=datetime.utcnow(),
            raw_data={"inference": inference},
            confidence=confidence,
        )
        self.sources.append(source)
        return source
    
    def _update_hash(self, data: Dict) -> None:
        """Atualiza hash de integridade"""
        data_str = json.dumps(data, sort_keys=True, default=str)
        if self._data_hash:
            combined = f"{self._data_hash}:{data_str}"
        else:
            combined = data_str
        self._data_hash = hashlib.sha256(combined.encode()).hexdigest()[:16]
    
    def has_unverified_data(self) -> bool:
        """Retorna True se há dados não verificáveis (inferências do LLM)"""
        return any(
            s.source_type == SourceType.LLM_INFERENCE 
            for s in self.sources
        )
    
    def get_providers_used(self) -> List[str]:
        """Lista de provedores cujos dados foram usados"""
        return list(set(
            s.provider for s in self.sources 
            if s.source_type in [SourceType.API_RESPONSE, SourceType.API_CALCULATED]
        ))
    
    def get_confidence_score(self) -> float:
        """
        Retorna score de confiança geral (0-1).
        
        Média ponderada das confianças, penalizando inferências.
        """
        if not self.sources:
            return 0.0
        
        total_confidence = sum(s.confidence for s in self.sources)
        return total_confidence / len(self.sources)
    
    def to_dict(self) -> Dict[str, Any]:
        """Serializa para incluir na resposta"""
        return {
            "sources": [s.to_dict() for s in self.sources],
            "providers_used": self.get_providers_used(),
            "confidence_score": self.get_confidence_score(),
            "has_unverified_data": self.has_unverified_data(),
            "data_hash": self._data_hash,
            "created_at": self.created_at.isoformat(),
        }
    
    def get_ui_summary(self) -> Dict[str, Any]:
        """
        Retorna resumo para exibição na UI.
        
        Formato otimizado para o frontend mostrar badges e avisos.
        """
        badges = []
        warnings = []
        
        # Agrupa por provider
        providers = {}
        for source in self.sources:
            if source.provider not in providers:
                providers[source.provider] = []
            providers[source.provider].append(source)
        
        # Gera badges
        for provider, sources in providers.items():
            if provider == "llm":
                warnings.append({
                    "type": "inference",
                    "message": "Algumas informações são estimativas do assistente",
                    "icon": "⚠️"
                })
            else:
                badges.append({
                    "provider": provider,
                    "actions": list(set(s.action for s in sources)),
                    "icon": "📊",
                    "label": f"Dados do {provider.title()}"
                })
        
        return {
            "badges": badges,
            "warnings": warnings,
            "confidence": self.get_confidence_score(),
            "verified": not self.has_unverified_data()
        }
