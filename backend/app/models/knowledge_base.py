"""
Knowledge Base Model - Documentos e fontes de dados para atendimento IA

Permite que o cliente faça upload de:
- PDFs (manuais, políticas, FAQs)
- Planilhas (tabelas de preços, disponibilidade)
- Textos (informações gerais)

Esses documentos servem como base de conhecimento para a IA responder perguntas.
"""

import enum
from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Enum, ForeignKey, Text, JSON, Float
from sqlalchemy.orm import relationship

from app.db.base import Base


class DocumentType(str, enum.Enum):
    """Tipos de documentos suportados"""
    PDF = "pdf"
    SPREADSHEET = "spreadsheet"  # xlsx, csv
    TEXT = "text"  # txt, md
    HTML = "html"  # páginas web scraped
    NOTION = "notion"  # integração futura
    

class DocumentStatus(str, enum.Enum):
    """Status do processamento do documento"""
    PENDING = "pending"        # Aguardando processamento
    PROCESSING = "processing"  # Sendo processado (extração de texto, chunking)
    READY = "ready"            # Pronto para uso
    ERROR = "error"            # Erro no processamento
    ARCHIVED = "archived"      # Arquivado (não usado pela IA)


class KnowledgeDocument(Base):
    """
    Documento na base de conhecimento.
    
    Cada documento é processado e dividido em chunks para busca semântica.
    A IA usa esses chunks para responder perguntas com contexto relevante.
    """
    
    __tablename__ = "knowledge_documents"
    
    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Identificação
    name = Column(String(255), nullable=False)  # Nome amigável
    description = Column(Text, nullable=True)   # Descrição opcional
    
    # Arquivo
    document_type = Column(String(20), nullable=False)  # pdf, spreadsheet, text, etc.
    file_path = Column(String(500), nullable=True)      # Caminho no storage (S3, local)
    file_size = Column(Integer, nullable=True)          # Tamanho em bytes
    file_hash = Column(String(64), nullable=True)       # SHA256 para detectar duplicatas
    original_filename = Column(String(255), nullable=True)
    
    # Processamento
    status = Column(String(20), default="pending")
    status_message = Column(Text, nullable=True)        # Mensagem de erro ou progresso
    
    # Conteúdo extraído
    extracted_text = Column(Text, nullable=True)        # Texto completo extraído
    chunk_count = Column(Integer, default=0)            # Número de chunks gerados
    
    # Metadados
    extra_metadata = Column(JSON, nullable=True)  # Info extra (páginas, autor, etc.)
    
    # Controle
    is_active = Column(Boolean, default=True)  # Se está ativo para uso pela IA
    priority = Column(Integer, default=0)       # Prioridade na busca (maior = mais relevante)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    processed_at = Column(DateTime, nullable=True)
    
    # Relationships
    workspace = relationship("Workspace", back_populates="knowledge_documents")
    chunks = relationship("KnowledgeChunk", back_populates="document", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<KnowledgeDocument(id={self.id}, name='{self.name}', status={self.status})>"


class KnowledgeChunk(Base):
    """
    Chunk de um documento para busca semântica.
    
    Documentos são divididos em pedaços menores para:
    1. Caber no contexto do LLM
    2. Permitir busca mais precisa
    3. Retornar apenas partes relevantes
    """
    
    __tablename__ = "knowledge_chunks"
    
    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Conteúdo
    content = Column(Text, nullable=False)              # Texto do chunk
    chunk_index = Column(Integer, nullable=False)       # Posição no documento
    
    # Localização no documento original
    page_number = Column(Integer, nullable=True)        # Para PDFs
    start_char = Column(Integer, nullable=True)         # Posição inicial
    end_char = Column(Integer, nullable=True)           # Posição final
    
    # Embedding para busca semântica (futuro: pgvector)
    # embedding = Column(Vector(1536), nullable=True)   # OpenAI ada-002
    embedding_model = Column(String(50), nullable=True)
    
    # Metadados
    extra_metadata = Column(JSON, nullable=True)        # Headers, contexto extra
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    document = relationship("KnowledgeDocument", back_populates="chunks")
    
    def __repr__(self):
        return f"<KnowledgeChunk(id={self.id}, doc_id={self.document_id}, index={self.chunk_index})>"


# Classificação das integrações para uso no atendimento
INTEGRATION_CATEGORIES = {
    # DADOS PARA ATENDIMENTO - A IA pode consultar para responder perguntas
    "data_source": {
        "description": "Fontes de dados que a IA pode consultar no atendimento",
        "providers": [
            "asaas",           # Consultar clientes, cobranças, pagamentos
            "asaas_sandbox",   # Sandbox do Asaas
            "google_calendar", # Verificar disponibilidade, eventos
            "rdstation_crm",   # Consultar dados de leads/clientes
        ],
        "allowed_actions": [
            "read",  # Pode ler/consultar
        ]
    },
    
    # AÇÕES PERMITIDAS NO ATENDIMENTO - A IA pode executar (com confirmação)
    "channel_actions": {
        "description": "Ações que a IA pode executar via canal de atendimento",
        "providers": [
            "asaas",           # Criar cobranças, enviar links de pagamento
            "asaas_sandbox",
            "google_calendar", # Agendar compromissos
        ],
        "allowed_actions": [
            "read",
            "create",  # Pode criar (com confirmação)
        ]
    },
    
    # CONTROLE INTERNO - Só disponível no painel web, não no atendimento
    "internal_only": {
        "description": "Integrações apenas para uso interno no painel",
        "providers": [
            "email",                 # Envio de emails internos
            "slack",                 # Notificações internas
            "rdstation_marketing",   # Automações de marketing
            "pagseguro",             # Gestão financeira
            "mercadopago",           # Gestão financeira
        ],
        "allowed_actions": [
            "read",
            "create",
            "update",
            "delete",
        ]
    }
}


def get_integration_category(provider: str) -> str:
    """Retorna a categoria de uma integração"""
    for category, config in INTEGRATION_CATEGORIES.items():
        if provider in config["providers"]:
            return category
    return "internal_only"  # Default: apenas interno


def is_available_for_channel(provider: str) -> bool:
    """Verifica se uma integração está disponível para canais de atendimento"""
    category = get_integration_category(provider)
    return category in ["data_source", "channel_actions"]


def get_allowed_actions_for_channel(provider: str) -> list:
    """Retorna as ações permitidas para uma integração no canal de atendimento"""
    category = get_integration_category(provider)
    if category == "internal_only":
        return []
    return INTEGRATION_CATEGORIES.get(category, {}).get("allowed_actions", [])
