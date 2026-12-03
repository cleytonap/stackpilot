"""
ActionGuard - Sistema de segurança para ações da IA

Valida e controla quais ações a IA pode executar baseado em:
- Políticas configuradas pelo workspace
- Categoria da ação (read/create/modify/delete)
- Limites de segurança (valor máximo, limite diário, etc.)
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Dict, Optional, Tuple
from enum import Enum

from app.models.ai_config import (
    AIConfig,
    ActionPolicy,
    ActionCategory,
)


class ActionDecision(str, Enum):
    """Decisão sobre a execução de uma ação"""
    ALLOW = "allow"              # Pode executar
    NOTIFY = "notify"            # Executa e notifica o dono
    BLOCK = "block"              # Bloqueado
    LIMIT_EXCEEDED = "limit_exceeded"  # Limite atingido


@dataclass
class ActionGuardResult:
    """Resultado da verificação de uma ação"""
    decision: ActionDecision
    action_name: str
    category: ActionCategory
    message: Optional[str] = None  # Mensagem para o contato


class ActionGuard:
    """
    Guarda de segurança para ações da IA.
    
    Verifica se uma ação pode ser executada baseado nas
    políticas e limites configurados pelo workspace.
    """
    
    def __init__(self, ai_config: AIConfig, db_session=None):
        """
        Inicializa o guard com a configuração do workspace.
        
        Args:
            ai_config: Configuração de IA do workspace
            db_session: Sessão do banco para verificar limites
        """
        self.config = ai_config
        self.db = db_session
    
    def check_action(
        self,
        action_name: str,
        params: Dict[str, Any],
        contact_identified: bool = False,
        category: Optional[ActionCategory] = None
    ) -> ActionGuardResult:
        """
        Verifica se uma ação pode ser executada.
        
        Args:
            action_name: Nome da ação (ex: "asaas_create_payment")
            params: Parâmetros da ação
            contact_identified: Se o contato foi identificado como cliente
            category: Categoria da ação (se já conhecida, pula inferência)
            
        Returns:
            ActionGuardResult com a decisão
        """
        # 1. Obter categoria da ação
        if category is None:
            raise ValueError(
                f"category is required for ActionGuard.check_action(). "
                f"Pass the category from agent.get_action_category(action_name)."
            )
        
        # 2. Verificar política específica ou padrão
        policy = self.config.get_action_policy(action_name, category)
        
        # 3. Aplicar verificações adicionais
        
        # 3a. Verificar se requer identificação do cliente
        if self._requires_customer_match(category) and not contact_identified:
            return ActionGuardResult(
                decision=ActionDecision.BLOCK,
                action_name=action_name,
                category=category,
                message="Preciso identificar você no sistema antes de fazer isso. Pode me informar seu CPF ou email?"
            )
        
        # 3b. Verificar limites de valor (para pagamentos)
        if "payment" in action_name or "cobranca" in action_name:
            value_check = self._check_payment_limits(params)
            if value_check:
                return value_check
        
        # 3c. Verificar limite diário de ações
        daily_check = self._check_daily_limit(action_name, category)
        if daily_check:
            return daily_check
        
        # 4. Aplicar política
        if policy == ActionPolicy.AUTO:
            return ActionGuardResult(
                decision=ActionDecision.ALLOW,
                action_name=action_name,
                category=category
            )
        
        elif policy == ActionPolicy.NOTIFY:
            return ActionGuardResult(
                decision=ActionDecision.NOTIFY,
                action_name=action_name,
                category=category,
                message="Executando ação e notificando responsável..."
            )

        elif policy == ActionPolicy.CONFIRM:
            # V2: confirmation is handled by _check_side_effect_guard in ToolExecutor.
            # ActionGuard no longer manages confirmation dialogs — just allow here.
            return ActionGuardResult(
                decision=ActionDecision.ALLOW,
                action_name=action_name,
                category=category,
            )

        else:  # BLOCKED
            return ActionGuardResult(
                decision=ActionDecision.BLOCK,
                action_name=action_name,
                category=category,
                message=self._get_block_message(action_name, category)
            )
    
    def _requires_customer_match(self, category: ActionCategory) -> bool:
        """Verifica se a categoria requer identificação do cliente."""
        require_match = self.config.get_limit("require_customer_match", False)
        if not require_match:
            return False
        
        # Leituras geralmente não precisam de identificação
        if category == ActionCategory.READ:
            return False
        
        return True
    
    def _check_payment_limits(self, params: Dict[str, Any]) -> Optional[ActionGuardResult]:
        """Verifica limites de valor para pagamentos."""
        max_amount = self.config.get_limit("max_payment_amount")
        if not max_amount:
            return None
        
        # Tentar extrair valor dos parâmetros
        value = params.get("value") or params.get("valor") or params.get("amount")
        if value is None:
            return None
        
        try:
            value = float(value)
        except (TypeError, ValueError):
            return None
        
        if value > max_amount:
            return ActionGuardResult(
                decision=ActionDecision.BLOCK,
                action_name="payment",
                category=ActionCategory.CREATE,
                message=f"O valor R$ {value:.2f} excede o limite permitido de R$ {max_amount:.2f}. "
                       f"Para valores maiores, entre em contato diretamente com a empresa."
            )
        
        return None
    
    def _check_daily_limit(self, action_name: str, category: ActionCategory) -> Optional[ActionGuardResult]:
        """Verifica limite diário de ações."""
        daily_limit = self.config.get_limit("daily_actions_limit")
        if not daily_limit or not self.db:
            return None
        
        # Só conta ações que modificam dados
        if category == ActionCategory.READ:
            return None
        
        # Contar ações do dia
        # TODO: Implementar contagem real no banco
        # Por enquanto, não bloqueia
        return None
    
    def _get_block_message(self, action_name: str, category: ActionCategory) -> str:
        """Retorna mensagem de bloqueio apropriada."""

        if "cancel" in action_name:
            return "Cancelamentos precisam ser feitos diretamente com a empresa. Posso ajudar com outra coisa?"

        return "Esta ação não está disponível no momento. Posso ajudar com outra coisa?"


def create_action_guard(workspace_id: int, db_session) -> Optional[ActionGuard]:
    """
    Factory para criar ActionGuard para um workspace.
    
    Args:
        workspace_id: ID do workspace
        db_session: Sessão do banco
        
    Returns:
        ActionGuard configurado ou None se não encontrar config
    """
    from app.models.ai_config import AIConfig
    
    ai_config = db_session.query(AIConfig).filter(
        AIConfig.workspace_id == workspace_id
    ).first()
    
    if not ai_config:
        # Criar config padrão
        ai_config = AIConfig(
            workspace_id=workspace_id,
            assistant_name="Assistente",
            is_enabled=True
        )
        db_session.add(ai_config)
        db_session.commit()
    
    return ActionGuard(ai_config, db_session)
