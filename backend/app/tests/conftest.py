"""
Test fixtures compartilhados para todos os testes.

Usa SQLite in-memory para testes unitários — não requer PostgreSQL ou Docker.
"""

import pytest
from datetime import datetime
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, Session

from app.db.base import Base


# Engine SQLite in-memory para testes
TEST_DATABASE_URL = "sqlite://"


@pytest.fixture(scope="session")
def test_engine():
    """Cria engine de teste com SQLite in-memory (uma vez por sessão)."""
    engine = create_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        echo=False,
    )
    
    # SQLite não suporta FK por padrão — habilitar
    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()
    
    # Importar todos os modelos para registrar no metadata
    from app.models.user import User  # noqa
    from app.models.workspace import Workspace, WorkspaceMember  # noqa
    from app.models.contact import Contact  # noqa
    from app.models.connect_token import ConnectToken  # noqa
    from app.models.api_credential import APICredential  # noqa
    from app.models.subscription import Subscription  # noqa
    from app.models.channel import Channel  # noqa
    from app.models.conversation import Conversation, ConversationMessage  # noqa
    from app.models.usage_log import UsageLog  # noqa
    from app.models.chat_message import ChatMessage  # noqa
    from app.models.ai_config import AIConfig  # noqa
    from app.models.query_trace import QueryTrace  # noqa

    # Criar todas as tabelas
    Base.metadata.create_all(bind=engine)
    
    yield engine
    
    engine.dispose()


@pytest.fixture
def db(test_engine) -> Session:
    """Cria sessão de teste com cleanup após cada teste."""
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    session = TestSession()
    
    # Limpar dados de testes anteriores (ordem importa por FKs)
    for table in reversed(Base.metadata.sorted_tables):
        try:
            session.execute(table.delete())
        except Exception:
            pass
    session.commit()
    
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def create_user(db):
    """Factory fixture para criar usuários de teste."""
    from app.models.user import User
    
    _counter = [0]
    
    def _create_user(
        email: str = None,
        full_name: str = "Test User",
        whatsapp_phone: str = None,
        company_name: str = None,
    ) -> User:
        _counter[0] += 1
        if email is None:
            email = f"test{_counter[0]}@example.com"
        
        user = User(
            email=email,
            hashed_password="hashed_test_password",
            full_name=full_name,
            whatsapp_phone=whatsapp_phone,
            whatsapp_verified=bool(whatsapp_phone),
            whatsapp_verified_at=datetime.utcnow() if whatsapp_phone else None,
            company_name=company_name,
            is_active=True,
            email_verified=False,
        )
        db.add(user)
        db.flush()
        return user
    
    return _create_user


@pytest.fixture
def create_workspace(db, create_user):
    """Factory fixture para criar workspaces de teste."""
    from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
    from app.models.subscription import Subscription, PlanType
    import secrets
    
    _counter = [0]
    
    def _create_workspace(
        owner=None,
        name: str = "Test Workspace",
    ) -> "Workspace":
        _counter[0] += 1
        if owner is None:
            owner = create_user()
        
        slug = f"{name.lower().replace(' ', '-')}-{secrets.token_hex(4)}"
        
        workspace = Workspace(
            name=name,
            slug=slug,
        )
        db.add(workspace)
        db.flush()
        
        # Criar membership de owner
        member = WorkspaceMember(
            workspace_id=workspace.id,
            user_id=owner.id,
            role=WorkspaceRole.OWNER.value,
            joined_at=datetime.utcnow(),
        )
        db.add(member)
        
        # Criar subscription FREE
        subscription = Subscription(
            workspace_id=workspace.id,
            plan_type=PlanType.FREE.value,
            is_active=True,
        )
        db.add(subscription)
        db.flush()
        
        return workspace
    
    return _create_workspace


@pytest.fixture
def create_contact(db, create_workspace):
    """Factory fixture para criar contatos de teste."""
    from app.models.contact import Contact
    
    _counter = [0]
    
    def _create_contact(
        workspace_id: int = None,
        channel_type: str = "whatsapp",
        channel_identifier: str = None,
        name: str = None,
        user_id: int = None,
        collected_data: dict = None,
    ) -> Contact:
        _counter[0] += 1
        
        # Criar workspace se não fornecido
        if workspace_id is None:
            workspace = create_workspace()
            workspace_id = workspace.id
        
        if channel_identifier is None:
            channel_identifier = f"+551199999{_counter[0]:04d}"
        
        contact = Contact(
            workspace_id=workspace_id,
            channel_type=channel_type,
            channel_identifier=channel_identifier,
            name=name,
            user_id=user_id,
            collected_data=collected_data,
            first_contact_at=datetime.utcnow(),
            last_contact_at=datetime.utcnow(),
        )
        db.add(contact)
        db.flush()
        return contact
    
    return _create_contact
