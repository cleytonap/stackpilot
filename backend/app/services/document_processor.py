"""
Document Processing Service - Extração de texto e chunking de documentos

Suporta:
- PDF (via PyMuPDF/fitz)
- Planilhas (xlsx, xls, csv via pandas)
- Texto (txt, md)
"""

import os
import logging
from typing import Optional, List, Tuple
from datetime import datetime

logger = logging.getLogger(__name__)


def extract_text_from_pdf(file_path: str) -> Tuple[str, dict]:
    """
    Extrai texto de um arquivo PDF.
    
    Returns:
        Tuple[str, dict]: (texto_extraído, metadados)
    """
    try:
        import fitz  # PyMuPDF
    except ImportError:
        # Fallback com pdfminer
        try:
            from pdfminer.high_level import extract_text
            text = extract_text(file_path)
            return text, {"pages": 0, "method": "pdfminer"}
        except ImportError:
            logger.error("Neither PyMuPDF nor pdfminer installed")
            return "", {"error": "PDF processing libraries not available"}
    
    text_content = []
    metadata = {"pages": 0, "method": "pymupdf"}
    
    try:
        doc = fitz.open(file_path)
        metadata["pages"] = len(doc)
        
        for page_num in range(len(doc)):
            page = doc[page_num]
            text = page.get_text()
            if text.strip():
                text_content.append(f"[Página {page_num + 1}]\n{text}")
        
        doc.close()
    except Exception as e:
        logger.error(f"Error extracting PDF: {e}")
        metadata["error"] = str(e)
    
    return "\n\n".join(text_content), metadata


def extract_text_from_spreadsheet(file_path: str) -> Tuple[str, dict]:
    """
    Extrai texto de planilha (xlsx, xls, csv).
    """
    try:
        import pandas as pd
    except ImportError:
        return "", {"error": "pandas not installed"}
    
    text_content = []
    metadata = {"sheets": 0, "rows": 0}
    
    try:
        extension = os.path.splitext(file_path)[1].lower()
        
        if extension == '.csv':
            df = pd.read_csv(file_path)
            sheets = {'Sheet1': df}
        else:
            sheets = pd.read_excel(file_path, sheet_name=None)
        
        metadata["sheets"] = len(sheets)
        
        for sheet_name, df in sheets.items():
            if not df.empty:
                metadata["rows"] = metadata.get("rows", 0) + len(df)
                text_content.append(f"[Planilha: {sheet_name}]")
                # Converter para texto tabular
                text_content.append(df.to_string(index=False))
                text_content.append("")
    
    except Exception as e:
        logger.error(f"Error extracting spreadsheet: {e}")
        metadata["error"] = str(e)
    
    return "\n".join(text_content), metadata


def extract_text_from_text(file_path: str) -> Tuple[str, dict]:
    """
    Extrai texto de arquivo TXT ou Markdown.
    """
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        return content, {"lines": content.count('\n') + 1}
    except UnicodeDecodeError:
        try:
            with open(file_path, 'r', encoding='latin-1') as f:
                content = f.read()
            return content, {"lines": content.count('\n') + 1, "encoding": "latin-1"}
        except Exception as e:
            return "", {"error": str(e)}


def extract_text(file_path: str, document_type: str) -> Tuple[str, dict]:
    """
    Extrai texto de qualquer tipo de documento suportado.
    """
    if document_type == "pdf":
        return extract_text_from_pdf(file_path)
    elif document_type == "spreadsheet":
        return extract_text_from_spreadsheet(file_path)
    elif document_type == "text":
        return extract_text_from_text(file_path)
    else:
        return "", {"error": f"Unsupported document type: {document_type}"}


def chunk_text(text: str, chunk_size: int = 1000, overlap: int = 100) -> List[dict]:
    """
    Divide texto em chunks menores para busca semântica.
    
    Args:
        text: Texto completo
        chunk_size: Tamanho aproximado de cada chunk (em caracteres)
        overlap: Sobreposição entre chunks
    
    Returns:
        Lista de chunks com metadados
    """
    if not text or not text.strip():
        return []
    
    chunks = []
    paragraphs = text.split('\n\n')
    
    current_chunk = ""
    current_start = 0
    chunk_index = 0
    
    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        
        # Se adicionar o parágrafo excede o tamanho, salva o chunk atual
        if len(current_chunk) + len(para) > chunk_size and current_chunk:
            chunks.append({
                "content": current_chunk.strip(),
                "chunk_index": chunk_index,
                "start_char": current_start,
                "end_char": current_start + len(current_chunk)
            })
            
            # Overlap: mantém parte do texto anterior
            if overlap > 0:
                overlap_text = current_chunk[-overlap:] if len(current_chunk) > overlap else current_chunk
                current_chunk = overlap_text + "\n\n" + para
            else:
                current_chunk = para
            
            current_start = current_start + len(current_chunk) - len(para) - 2
            chunk_index += 1
        else:
            if current_chunk:
                current_chunk += "\n\n" + para
            else:
                current_chunk = para
    
    # Salvar último chunk
    if current_chunk.strip():
        chunks.append({
            "content": current_chunk.strip(),
            "chunk_index": chunk_index,
            "start_char": current_start,
            "end_char": current_start + len(current_chunk)
        })
    
    return chunks


def process_document(document_id: int, db_session) -> bool:
    """
    Processa um documento: extrai texto e cria chunks.
    
    Args:
        document_id: ID do documento no banco
        db_session: Sessão do SQLAlchemy
    
    Returns:
        True se processou com sucesso
    """
    from app.models.knowledge_base import KnowledgeDocument, KnowledgeChunk, DocumentStatus
    
    document = db_session.query(KnowledgeDocument).filter(
        KnowledgeDocument.id == document_id
    ).first()
    
    if not document:
        logger.error(f"Document {document_id} not found")
        return False
    
    logger.info(f"Processing document {document_id}: {document.name}")
    
    # Atualizar status para processando
    document.status = DocumentStatus.PROCESSING.value
    document.status_message = "Extraindo texto do documento..."
    db_session.commit()
    
    try:
        # Extrair texto
        if not document.file_path or not os.path.exists(document.file_path):
            raise FileNotFoundError(f"File not found: {document.file_path}")
        
        extracted_text, metadata = extract_text(document.file_path, document.document_type)
        
        if not extracted_text:
            raise ValueError(f"No text extracted from document. Metadata: {metadata}")
        
        # Salvar texto extraído
        document.extracted_text = extracted_text
        document.extra_metadata = metadata
        document.status_message = "Dividindo em chunks..."
        db_session.commit()
        
        # Criar chunks
        chunks = chunk_text(extracted_text)
        
        # Limpar chunks antigos
        db_session.query(KnowledgeChunk).filter(
            KnowledgeChunk.document_id == document_id
        ).delete()
        
        # Inserir novos chunks
        for chunk_data in chunks:
            chunk = KnowledgeChunk(
                document_id=document_id,
                content=chunk_data["content"],
                chunk_index=chunk_data["chunk_index"],
                start_char=chunk_data.get("start_char"),
                end_char=chunk_data.get("end_char")
            )
            db_session.add(chunk)
        
        # Atualizar documento
        document.chunk_count = len(chunks)
        document.status = DocumentStatus.READY.value
        document.status_message = f"Processado com sucesso. {len(chunks)} chunks criados."
        document.processed_at = datetime.utcnow()
        
        db_session.commit()
        
        logger.info(f"Document {document_id} processed successfully: {len(chunks)} chunks")
        return True
        
    except Exception as e:
        logger.error(f"Error processing document {document_id}: {e}")
        document.status = DocumentStatus.ERROR.value
        document.status_message = str(e)
        db_session.commit()
        return False
