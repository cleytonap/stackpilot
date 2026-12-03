"""Create knowledge base tables

Revision ID: 20260112_kb
Revises: 20260112_multichannel
Create Date: 2026-01-12

Tabelas para base de conhecimento:
- knowledge_documents: Documentos (PDFs, planilhas, textos)
- knowledge_chunks: Chunks para busca semântica
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers
revision = '20260112_kb'
down_revision = 'multichannel_001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Knowledge Documents table
    op.create_table(
        'knowledge_documents',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('workspace_id', sa.Integer(), nullable=False),
        
        # Identificação
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        
        # Arquivo
        sa.Column('document_type', sa.String(20), nullable=False),
        sa.Column('file_path', sa.String(500), nullable=True),
        sa.Column('file_size', sa.Integer(), nullable=True),
        sa.Column('file_hash', sa.String(64), nullable=True),
        sa.Column('original_filename', sa.String(255), nullable=True),
        
        # Processamento
        sa.Column('status', sa.String(20), server_default='pending'),
        sa.Column('status_message', sa.Text(), nullable=True),
        
        # Conteúdo extraído
        sa.Column('extracted_text', sa.Text(), nullable=True),
        sa.Column('chunk_count', sa.Integer(), server_default='0'),
        
        # Metadados
        sa.Column('extra_metadata', sa.JSON(), nullable=True),
        
        # Controle
        sa.Column('is_active', sa.Boolean(), server_default='true'),
        sa.Column('priority', sa.Integer(), server_default='0'),
        
        # Timestamps
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now()),
        sa.Column('processed_at', sa.DateTime(), nullable=True),
        
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
    )
    
    op.create_index('ix_knowledge_documents_workspace_id', 'knowledge_documents', ['workspace_id'])
    op.create_index('ix_knowledge_documents_status', 'knowledge_documents', ['status'])
    op.create_index('ix_knowledge_documents_file_hash', 'knowledge_documents', ['file_hash'])
    
    # Knowledge Chunks table
    op.create_table(
        'knowledge_chunks',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('document_id', sa.Integer(), nullable=False),
        
        # Conteúdo
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('chunk_index', sa.Integer(), nullable=False),
        
        # Localização no documento original
        sa.Column('page_number', sa.Integer(), nullable=True),
        sa.Column('start_char', sa.Integer(), nullable=True),
        sa.Column('end_char', sa.Integer(), nullable=True),
        
        # Embedding (futuro: pgvector)
        sa.Column('embedding_model', sa.String(50), nullable=True),
        
        # Metadados
        sa.Column('extra_metadata', sa.JSON(), nullable=True),
        
        # Timestamps
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now()),
        
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['document_id'], ['knowledge_documents.id'], ondelete='CASCADE'),
    )
    
    op.create_index('ix_knowledge_chunks_document_id', 'knowledge_chunks', ['document_id'])
    op.create_index('ix_knowledge_chunks_document_index', 'knowledge_chunks', ['document_id', 'chunk_index'])


def downgrade() -> None:
    op.drop_table('knowledge_chunks')
    op.drop_table('knowledge_documents')
