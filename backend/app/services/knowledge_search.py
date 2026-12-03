"""
Knowledge Base Search Service - Busca de informações na base de conhecimento

Busca chunks relevantes baseado em:
- Correspondência de palavras-chave
- Prioridade do documento
- Status ativo
"""

import logging
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import func, desc

from app.models.knowledge_base import KnowledgeDocument, KnowledgeChunk, DocumentStatus

logger = logging.getLogger(__name__)


def search_knowledge_base(
    db: Session,
    workspace_id: int,
    query: str,
    max_chunks: int = 5,
    min_relevance: float = 0.0
) -> List[Dict[str, Any]]:
    """
    Busca chunks relevantes na base de conhecimento.
    """
    print(f"[KB] Searching knowledge base for workspace {workspace_id}", flush=True)
    
    # Obter documentos ativos do workspace
    documents = db.query(KnowledgeDocument).filter(
        KnowledgeDocument.workspace_id == workspace_id,
        KnowledgeDocument.status == DocumentStatus.READY.value,
        KnowledgeDocument.is_active == True
    ).all()
    
    print(f"[KB] Found {len(documents)} active documents", flush=True)
    
    if not documents:
        return []
    
    document_ids = [d.id for d in documents]
    print(f"[KB] Document IDs: {document_ids}", flush=True)
    
    # Obter todos os chunks dos documentos ativos
    chunks = db.query(KnowledgeChunk).filter(
        KnowledgeChunk.document_id.in_(document_ids)
    ).all()
    
    print(f"[KB] Found {len(chunks)} chunks", flush=True)
    
    if not chunks:
        return []
    
    # Retornar TODOS os chunks disponíveis (simplificado para debug)
    result_chunks = []
    for chunk in chunks[:max_chunks]:
        doc = next((d for d in documents if d.id == chunk.document_id), None)
        result_chunks.append({
            'chunk_id': chunk.id,
            'document_id': chunk.document_id,
            'document_name': doc.name if doc else 'Unknown',
            'content': chunk.content,
            'score': 1.0,
            'chunk_index': chunk.chunk_index
        })
        print(f"[KB] Added chunk {chunk.id}, content length: {len(chunk.content)}", flush=True)
    
    print(f"[KB] Returning {len(result_chunks)} chunks", flush=True)
    return result_chunks


def format_knowledge_context(chunks: List[Dict[str, Any]], max_chars: int = 4000) -> str:
    """
    Formata chunks para incluir no contexto da IA.
    """
    print(f"[KB] Formatting {len(chunks)} chunks", flush=True)
    
    if not chunks:
        print("[KB] No chunks to format!", flush=True)
        return ""
    
    lines = ["## Informações da Base de Conhecimento:", ""]
    
    for i, chunk in enumerate(chunks):
        content = chunk.get('content', '')
        doc_name = chunk.get('document_name', 'Documento')
        chunk_text = f"**[{doc_name}]:**\n{content}\n"
        lines.append(chunk_text)
        print(f"[KB] Added chunk {i+1} to context, {len(content)} chars", flush=True)
    
    result = "\n".join(lines)
    print(f"[KB] Final context length: {len(result)} chars", flush=True)
    return result


def get_knowledge_context(db: Session, workspace_id: int, user_message: str) -> str:
    """
    Função de conveniência para obter contexto formatado.
    """
    print(f"[KB] get_knowledge_context called", flush=True)
    chunks = search_knowledge_base(db, workspace_id, user_message)
    print(f"[KB] search returned {len(chunks)} chunks", flush=True)
    result = format_knowledge_context(chunks)
    print(f"[KB] format returned {len(result)} chars", flush=True)
    return result
