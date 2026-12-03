import pytest
from app.services.trace_logger import TraceLogger
from app.models.query_trace import QueryTrace
from app.orchestrator.verified_response import create_verified_response
from app.verification.data_provenance import DataProvenance

@pytest.fixture
def mock_verified_response():
    provenance = DataProvenance()
    provenance.add_from_api(provider="test_provider", action="test_action", data={"foo": "bar"}, request_id="123")
    
    return create_verified_response(
        content="Test LLM Response",
        provenance=provenance,
        tool_calls=["test_tool_call"],
        execution_time_ms=150,
        trace=[{"step": 1, "type": "user_query", "content": "hello"}],
        is_failed=False,
        input_tokens=10,
        output_tokens=20,
        total_cost_usd=0.001,
        llm_calls_count=1,
        rounds_executed=2,
        terminated_reason="natural",
        model="gpt-4o",
        llm_provider="openai",
        provider_metadata={"foo": "bar"}
    )

def test_save_trace(db, mock_verified_response, create_user):
    user = create_user()
    logger = TraceLogger(db)
    
    trace = logger.save_trace(
        result=mock_verified_response,
        user_id=user.id,
        query="hello",
        is_owner_channel=False,
    )
    
    assert trace is not None
    assert trace.id is not None
    assert trace.user_id == user.id
    assert trace.user_query == "hello"
    assert "Test LLM Response" in trace.response_content
    assert trace.model == "gpt-4o"
    assert trace.total_cost_usd == 0.001
    assert trace.llm_provider == "openai"
    assert trace.execution_time_ms == 150
    assert trace.rounds_executed == 2
    assert trace.is_failed is False
    assert trace.provider_metadata == {"foo": "bar"}
    assert trace.tool_calls_made == ["test_tool_call"]
    assert "test_provider" in trace.providers_used
    
    # Check that it builds the AI metadata dict properly
    meta = TraceLogger.build_ai_metadata(mock_verified_response, trace.id)
    assert meta["trace_id"] == trace.id
    assert meta["cost_usd"] == 0.001
    assert meta["tokens_used"] == 30

def test_save_trace_failed(db, create_user):
    user = create_user()
    provenance = DataProvenance()
    response = create_verified_response(
        content="Error string",
        provenance=provenance,
        is_failed=True,
    )
    
    # TraceLogger calls _log_llm_usage which might fail securely without breaking save_trace 
    # but let's use a try-except similarly to the actual implementation or just assert it returns a trace.
    logger = TraceLogger(db)
    trace = logger.save_trace(
        result=response,
        user_id=user.id,
        query="failing query",
    )
    
    assert trace is not None
    assert trace.is_failed is True
    assert trace.user_query == "failing query"
