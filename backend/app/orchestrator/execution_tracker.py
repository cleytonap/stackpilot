"""
Execution Tracker - Rastreia e emite eventos durante execução de queries

Este módulo permite:
- Feedback em tempo real para o usuário (superficial)
- Debug completo para admins (detalhado)
"""

import asyncio
import json
import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, AsyncGenerator, Callable, Dict, List, Optional


class ExecutionStage(Enum):
    """Estágios da execução de uma query"""
    RECEIVED = "received"           # Query recebida
    ANALYZING = "analyzing"         # LLM analisando a pergunta
    IDENTIFYING_TOOLS = "identifying_tools"  # Identificando ferramentas necessárias
    CALLING_API = "calling_api"     # Chamando API externa
    PROCESSING_RESULT = "processing_result"  # Processando resultado
    FORMATTING = "formatting"       # Formatando resposta final
    COMPLETE = "complete"           # Completo
    ERROR = "error"                 # Erro


@dataclass
class ExecutionStep:
    """Um passo da execução"""
    stage: ExecutionStage
    message: str                    # Mensagem amigável para o usuário
    detail: Optional[str] = None    # Detalhe técnico (para admins)
    data: Optional[Dict] = None     # Dados completos (para debug)
    timestamp: datetime = field(default_factory=datetime.utcnow)
    duration_ms: int = 0
    
    def to_user_dict(self) -> Dict[str, Any]:
        """Versão simplificada para usuário comum"""
        return {
            "stage": self.stage.value,
            "message": self.message,
            "timestamp": self.timestamp.isoformat(),
        }
    
    def to_admin_dict(self) -> Dict[str, Any]:
        """Versão completa para admin/debug"""
        return {
            "stage": self.stage.value,
            "message": self.message,
            "detail": self.detail,
            "data": self.data,
            "timestamp": self.timestamp.isoformat(),
            "duration_ms": self.duration_ms,
        }


class ExecutionTracker:
    """
    Rastreia a execução de uma query e emite eventos.
    
    Uso:
        tracker = ExecutionTracker(is_admin=False)
        
        async for event in tracker.stream_events():
            yield f"data: {json.dumps(event)}\n\n"
        
        # Em outra coroutine:
        tracker.emit("analyzing", "Analisando sua pergunta...")
        tracker.emit_api_call("asaas", "get_balance", {"balance": 1500})
    """
    
    # Mensagens amigáveis para cada estágio
    FRIENDLY_MESSAGES = {
        ExecutionStage.RECEIVED: "Recebi sua pergunta",
        ExecutionStage.ANALYZING: "Analisando sua pergunta...",
        ExecutionStage.IDENTIFYING_TOOLS: "Identificando o que preciso fazer...",
        ExecutionStage.CALLING_API: "Consultando {provider}...",
        ExecutionStage.PROCESSING_RESULT: "Processando informações...",
        ExecutionStage.FORMATTING: "Preparando a resposta...",
        ExecutionStage.COMPLETE: "Pronto!",
        ExecutionStage.ERROR: "Ops, algo deu errado",
    }
    
    def __init__(self, is_admin: bool = False):
        self.is_admin = is_admin
        self.steps: List[ExecutionStep] = []
        self._queue: asyncio.Queue = asyncio.Queue()
        self._start_time = time.time()
        self._last_step_time = self._start_time
        self._is_complete = False
    
    def emit(
        self,
        stage: ExecutionStage,
        message: Optional[str] = None,
        detail: Optional[str] = None,
        data: Optional[Dict] = None
    ) -> None:
        """Emite um evento de execução"""
        now = time.time()
        duration_ms = int((now - self._last_step_time) * 1000)
        self._last_step_time = now
        
        if message is None:
            message = self.FRIENDLY_MESSAGES.get(stage, "Processando...")
        
        step = ExecutionStep(
            stage=stage,
            message=message,
            detail=detail,
            data=data,
            duration_ms=duration_ms
        )
        self.steps.append(step)
        
        # Coloca na fila para streaming
        self._queue.put_nowait(step)
        
        if stage in [ExecutionStage.COMPLETE, ExecutionStage.ERROR]:
            self._is_complete = True
    
    def emit_start(self, query: str) -> None:
        """Emite evento de início"""
        self.emit(
            ExecutionStage.RECEIVED,
            detail=f"Query: {query[:100]}..."
        )
    
    def emit_analyzing(self) -> None:
        """Emite evento de análise"""
        self.emit(ExecutionStage.ANALYZING)
    
    def emit_identifying_tools(self, available_tools: List[str]) -> None:
        """Emite evento de identificação de ferramentas"""
        self.emit(
            ExecutionStage.IDENTIFYING_TOOLS,
            detail=f"Ferramentas disponíveis: {', '.join(available_tools[:5])}...",
            data={"available_tools": available_tools} if self.is_admin else None
        )
    
    def emit_api_call(
        self,
        provider: str,
        action: str,
        params: Optional[Dict] = None
    ) -> None:
        """Emite evento de chamada de API"""
        message = self.FRIENDLY_MESSAGES[ExecutionStage.CALLING_API].format(provider=provider.title())
        
        self.emit(
            ExecutionStage.CALLING_API,
            message=message,
            detail=f"{provider}.{action}",
            data={
                "provider": provider,
                "action": action,
                "params": params
            } if self.is_admin else None
        )
    
    def emit_api_result(
        self,
        provider: str,
        action: str,
        success: bool,
        result: Optional[Dict] = None,
        error: Optional[str] = None
    ) -> None:
        """Emite evento de resultado de API"""
        if success:
            message = f"Dados do {provider.title()} recebidos ✓"
        else:
            message = f"Erro ao consultar {provider.title()}"
        
        self.emit(
            ExecutionStage.PROCESSING_RESULT,
            message=message,
            detail=f"{provider}.{action}: {'OK' if success else error}",
            data={
                "provider": provider,
                "action": action,
                "success": success,
                "result": result if self.is_admin else None,
                "error": error
            }
        )
    
    def emit_formatting(self) -> None:
        """Emite evento de formatação"""
        self.emit(ExecutionStage.FORMATTING)
    
    def emit_complete(self, response_preview: Optional[str] = None) -> None:
        """Emite evento de conclusão"""
        total_time = int((time.time() - self._start_time) * 1000)
        
        self.emit(
            ExecutionStage.COMPLETE,
            detail=f"Total: {total_time}ms",
            data={
                "total_time_ms": total_time,
                "steps_count": len(self.steps),
                "response_preview": response_preview[:100] if response_preview else None
            }
        )
    
    def emit_error(self, error: str) -> None:
        """Emite evento de erro"""
        self.emit(
            ExecutionStage.ERROR,
            message="Desculpe, ocorreu um erro",
            detail=error
        )
    
    async def stream_events(self) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Gera eventos para streaming SSE.
        
        Yields:
            Dicts formatados para o cliente
        """
        while not self._is_complete or not self._queue.empty():
            try:
                step = await asyncio.wait_for(self._queue.get(), timeout=30.0)
                
                if self.is_admin:
                    yield step.to_admin_dict()
                else:
                    yield step.to_user_dict()
                    
            except asyncio.TimeoutError:
                # Envia heartbeat para manter conexão
                yield {"type": "heartbeat", "timestamp": datetime.utcnow().isoformat()}
    
    def get_summary(self) -> Dict[str, Any]:
        """Retorna resumo da execução (para logs/debug)"""
        return {
            "total_steps": len(self.steps),
            "total_time_ms": int((time.time() - self._start_time) * 1000),
            "stages": [s.stage.value for s in self.steps],
            "api_calls": [
                s.data for s in self.steps 
                if s.stage == ExecutionStage.CALLING_API and s.data
            ],
            "is_admin_view": self.is_admin,
        }
    
    def get_debug_log(self) -> List[Dict[str, Any]]:
        """Retorna log completo para debug de admin"""
        return [step.to_admin_dict() for step in self.steps]
