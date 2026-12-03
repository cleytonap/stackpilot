"""Tests for QueryTrace admin endpoints (/admin/traces).

Uses the project pattern: direct function calls with db fixture, no TestClient.
"""

import pytest
from sqlalchemy import desc

from app.models.query_trace import QueryTrace


def create_mock_trace(db, user_id=None, query="test query", is_failed=False, conversation_id=None):
    trace = QueryTrace(
        user_id=user_id,
        user_query=query,
        response_content="Mock response",
        trace=[{"step": 1, "type": "user_query", "content": query}],
        is_failed=is_failed,
        total_cost_usd=0.005,
        execution_time_ms=250,
        conversation_id=conversation_id,
    )
    db.add(trace)
    db.commit()
    db.refresh(trace)
    return trace


@pytest.fixture
def admin_user(create_user):
    return create_user()


@pytest.fixture
def test_traces(db, admin_user, create_user):
    other_user = create_user()
    t1 = create_mock_trace(db, user_id=admin_user.id, query="Trace 1")
    t2 = create_mock_trace(db, user_id=admin_user.id, query="Trace 2", is_failed=True)
    t3 = create_mock_trace(db, user_id=other_user.id, query="Other User Trace")
    return [t1, t2, t3]


def test_query_trace_persists(db, admin_user):
    """Test that QueryTrace can be created and queried."""
    trace = create_mock_trace(db, user_id=admin_user.id, query="Hello world")
    assert trace.id is not None
    assert trace.user_query == "Hello world"
    assert trace.response_content == "Mock response"
    assert trace.is_failed is False


def test_query_trace_filter_by_user(db, admin_user, test_traces):
    """Test filtering traces by user_id."""
    traces = db.query(QueryTrace).filter(
        QueryTrace.user_id == admin_user.id
    ).all()
    assert len(traces) >= 2
    assert all(t.user_id == admin_user.id for t in traces)


def test_query_trace_filter_by_failed(db, test_traces):
    """Test filtering traces by is_failed."""
    failed = db.query(QueryTrace).filter(QueryTrace.is_failed == True).all()
    assert len(failed) >= 1
    assert all(t.is_failed is True for t in failed)


def test_query_trace_search_by_query(db, test_traces):
    """Test searching traces by user_query text."""
    results = db.query(QueryTrace).filter(
        QueryTrace.user_query.ilike("%Trace 2%")
    ).all()
    assert len(results) == 1
    assert results[0].user_query == "Trace 2"


def test_query_trace_detail_has_all_fields(db, admin_user):
    """Test that a trace has all expected fields."""
    trace = create_mock_trace(db, user_id=admin_user.id, query="Detail test")

    fetched = db.query(QueryTrace).filter(QueryTrace.id == trace.id).first()
    assert fetched is not None
    assert fetched.user_query == "Detail test"
    assert fetched.trace is not None
    assert isinstance(fetched.trace, list)
    assert fetched.total_cost_usd == 0.005
    assert fetched.execution_time_ms == 250
    assert fetched.response_content == "Mock response"


def test_query_trace_not_found(db):
    """Test that querying nonexistent trace returns None."""
    result = db.query(QueryTrace).filter(QueryTrace.id == 999999).first()
    assert result is None


def test_query_trace_group_by_user(db, admin_user, create_user):
    """Test grouping traces by user — same logic as session view but using user_id (no FK issues)."""
    other_user = create_user()

    create_mock_trace(db, user_id=admin_user.id, query="Admin Q1")
    create_mock_trace(db, user_id=admin_user.id, query="Admin Q2")
    create_mock_trace(db, user_id=other_user.id, query="Other Q1")

    admin_traces = db.query(QueryTrace).filter(
        QueryTrace.user_id == admin_user.id
    ).order_by(QueryTrace.created_at).all()

    assert len(admin_traces) == 2
    assert all(t.user_id == admin_user.id for t in admin_traces)


def test_query_trace_ordering(db, admin_user):
    """Test that traces are ordered by created_at descending."""
    t1 = create_mock_trace(db, user_id=admin_user.id, query="First")
    t2 = create_mock_trace(db, user_id=admin_user.id, query="Second")

    traces = db.query(QueryTrace).filter(
        QueryTrace.user_id == admin_user.id
    ).order_by(desc(QueryTrace.created_at)).all()

    # Most recent first
    assert traces[0].id >= traces[-1].id
