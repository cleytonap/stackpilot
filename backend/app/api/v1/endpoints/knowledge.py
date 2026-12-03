"""
Knowledge Base API - Upload e gerenciamento de documentos

Endpoints para:
- Upload de documentos (PDF, Excel, TXT)
- Listar documentos do workspace
- Deletar documentos
- Reprocessar documentos
"""

import os
import hashlib
from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form, BackgroundTasks
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.deps import get_db, get_current_active_user
from app.core.config import settings
from app.models.user import User
from app.models.knowledge_base import KnowledgeDocument, KnowledgeChunk, DocumentType, DocumentStatus

router = APIRouter()

# Configurações de upload
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
ALLOWED_EXTENSIONS = {
    'pdf': DocumentType.PDF,
    'xlsx': DocumentType.SPREADSHEET,
    'xls': DocumentType.SPREADSHEET,
    'csv': DocumentType.SPREADSHEET,
    'txt': DocumentType.TEXT,
    'md': DocumentType.TEXT,
}
UPLOAD_DIR = os.path.join(os.path.dirname(__file__), '..', '..', '..', '..', 'uploads', 'knowledge')


# Schemas
class DocumentResponse(BaseModel):
    """Schema de resposta do documento"""
    id: int
    name: str
    description: Optional[str]
    document_type: str
    original_filename: Optional[str]
    file_size: Optional[int]
    status: str
    status_message: Optional[str]
    chunk_count: int
    is_active: bool
    priority: int
    created_at: datetime
    processed_at: Optional[datetime]
    
    class Config:
        from_attributes = True


class DocumentUpdate(BaseModel):
    """Schema para atualizar documento"""
    name: Optional[str] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None
    priority: Optional[int] = None


def get_user_workspace_id(user: User) -> int:
    """Obtém o workspace_id do usuário atual."""
    workspace = user.get_primary_workspace()
    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User has no workspace"
        )
    return workspace.id


def get_file_extension(filename: str) -> str:
    """Extrai extensão do arquivo."""
    return filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''


def calculate_file_hash(content: bytes) -> str:
    """Calcula hash SHA256 do conteúdo."""
    return hashlib.sha256(content).hexdigest()


# Endpoints

@router.get("/documents", response_model=List[DocumentResponse])
def list_documents(
    status_filter: Optional[str] = None,
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Lista todos os documentos do workspace."""
    workspace_id = get_user_workspace_id(current_user)
    
    query = db.query(KnowledgeDocument).filter(
        KnowledgeDocument.workspace_id == workspace_id
    )
    
    if status_filter:
        query = query.filter(KnowledgeDocument.status == status_filter)
    
    if is_active is not None:
        query = query.filter(KnowledgeDocument.is_active == is_active)
    
    documents = query.order_by(KnowledgeDocument.created_at.desc()).all()
    
    return documents


@router.post("/documents/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    name: str = Form(None),
    description: str = Form(None),
    background_tasks: BackgroundTasks = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Upload de documento para a base de conhecimento.
    
    Formatos aceitos: PDF, Excel (xlsx, xls), CSV, TXT, Markdown
    Tamanho máximo: 10MB
    """
    workspace_id = get_user_workspace_id(current_user)
    
    # Validar extensão
    extension = get_file_extension(file.filename or '')
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Formato não suportado. Use: {', '.join(ALLOWED_EXTENSIONS.keys())}"
        )
    
    # Ler conteúdo
    content = await file.read()
    
    # Validar tamanho
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Arquivo muito grande. Máximo: {MAX_FILE_SIZE // (1024*1024)}MB"
        )
    
    # Calcular hash para evitar duplicatas
    file_hash = calculate_file_hash(content)
    
    # Verificar duplicata
    existing = db.query(KnowledgeDocument).filter(
        KnowledgeDocument.workspace_id == workspace_id,
        KnowledgeDocument.file_hash == file_hash
    ).first()
    
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Este arquivo já foi enviado anteriormente"
        )
    
    # Criar diretório de upload se não existir
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    
    # Salvar arquivo
    file_path = os.path.join(UPLOAD_DIR, f"{workspace_id}_{file_hash}.{extension}")
    with open(file_path, 'wb') as f:
        f.write(content)
    
    # Criar registro no banco
    document = KnowledgeDocument(
        workspace_id=workspace_id,
        name=name or file.filename or 'Documento sem nome',
        description=description,
        document_type=ALLOWED_EXTENSIONS[extension].value,
        file_path=file_path,
        file_size=len(content),
        file_hash=file_hash,
        original_filename=file.filename,
        status=DocumentStatus.PENDING.value,
        status_message="Aguardando processamento"
    )
    
    db.add(document)
    db.commit()
    db.refresh(document)
    
    # Processar documento em background para não bloquear resposta
    from app.services.document_processor import process_document
    if background_tasks:
        background_tasks.add_task(process_document_sync, document.id)
    else:
        # Fallback: processar síncronamente
        process_document_sync(document.id)
    
    return document


def process_document_sync(document_id: int):
    """Wrapper para processamento síncrono com nova sessão DB."""
    from app.db.session import SessionLocal
    from app.services.document_processor import process_document
    
    db = SessionLocal()
    try:
        process_document(document_id, db)
    finally:
        db.close()


@router.get("/documents/{document_id}", response_model=DocumentResponse)
def get_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Obtém detalhes de um documento específico."""
    workspace_id = get_user_workspace_id(current_user)
    
    document = db.query(KnowledgeDocument).filter(
        KnowledgeDocument.id == document_id,
        KnowledgeDocument.workspace_id == workspace_id
    ).first()
    
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Documento não encontrado"
        )
    
    return document


@router.patch("/documents/{document_id}", response_model=DocumentResponse)
def update_document(
    document_id: int,
    update_data: DocumentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Atualiza metadados de um documento."""
    workspace_id = get_user_workspace_id(current_user)
    
    document = db.query(KnowledgeDocument).filter(
        KnowledgeDocument.id == document_id,
        KnowledgeDocument.workspace_id == workspace_id
    ).first()
    
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Documento não encontrado"
        )
    
    # Atualizar campos
    update_dict = update_data.model_dump(exclude_unset=True)
    for field, value in update_dict.items():
        setattr(document, field, value)
    
    document.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(document)
    
    return document


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Remove um documento e seus chunks."""
    workspace_id = get_user_workspace_id(current_user)
    
    document = db.query(KnowledgeDocument).filter(
        KnowledgeDocument.id == document_id,
        KnowledgeDocument.workspace_id == workspace_id
    ).first()
    
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Documento não encontrado"
        )
    
    # Remover arquivo físico
    if document.file_path and os.path.exists(document.file_path):
        try:
            os.remove(document.file_path)
        except OSError:
            pass  # Ignora erro se não conseguir remover
    
    # Remover chunks (cascade já deve fazer isso)
    db.query(KnowledgeChunk).filter(
        KnowledgeChunk.document_id == document_id
    ).delete()
    
    # Remover documento
    db.delete(document)
    db.commit()
    
    return None


@router.post("/documents/{document_id}/reprocess", response_model=DocumentResponse)
def reprocess_document(
    document_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Reprocessa um documento (extrai texto novamente)."""
    workspace_id = get_user_workspace_id(current_user)
    
    document = db.query(KnowledgeDocument).filter(
        KnowledgeDocument.id == document_id,
        KnowledgeDocument.workspace_id == workspace_id
    ).first()
    
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Documento não encontrado"
        )
    
    # Limpar chunks antigos
    db.query(KnowledgeChunk).filter(
        KnowledgeChunk.document_id == document_id
    ).delete()
    
    # Resetar status
    document.status = DocumentStatus.PENDING.value
    document.status_message = "Aguardando reprocessamento"
    document.chunk_count = 0
    document.extracted_text = None
    document.processed_at = None
    document.updated_at = datetime.utcnow()
    
    db.commit()
    db.refresh(document)
    
    # Processar em background
    background_tasks.add_task(process_document_sync, document.id)
    
    return document
