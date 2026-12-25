from langchain_core.messages import AIMessage

from aioa.llm.reasoning.model_output_schema import (
    InvestigationDecision,
    InvestigationResponse,
)
from aioa.llm.reasoning.response_processor import (
    ModelResponseType,
    process_model_response,
)


def create_valid_investigation_response() -> InvestigationResponse:
    return InvestigationResponse(
        decision=InvestigationDecision.INVESTIGATE,
        rationale="Additional evidence is required to evaluate the possible causes.",
    )


def test_process_model_response_returns_tool_calls() -> None:
    tool_call = {
        "name": "search_api_gateway_logs",
        "args": {"correlation_id": "REQ-123"},
        "id": "call_123",
        "type": "tool_call",
    }
    response = AIMessage(
        content="",
        tool_calls=[tool_call],
    )

    result = process_model_response(response)

    assert result.response_type == ModelResponseType.TOOL_CALLS
    assert result.tool_calls == [tool_call]
    assert result.tool_calls[0]["id"] == "call_123"
    assert result.investigation_response is None
    assert result.error is None


def test_process_model_response_returns_parsed_investigation_response() -> None:
    investigation_response = create_valid_investigation_response()
    response = AIMessage(
        content="",
        additional_kwargs={"parsed": investigation_response},
    )

    result = process_model_response(response)

    assert result.response_type == ModelResponseType.INVESTIGATION_RESPONSE
    assert result.investigation_response == investigation_response
    assert result.tool_calls == []
    assert result.error is None


def test_process_model_response_validates_parsed_dictionary() -> None:
    parsed_response = {
        "decision": "INVESTIGATE",
        "rationale": "Additional evidence is required to evaluate the possible causes.",
    }
    response = AIMessage(
        content="",
        additional_kwargs={"parsed": parsed_response},
    )

    result = process_model_response(response)

    assert result.response_type == ModelResponseType.INVESTIGATION_RESPONSE
    assert result.investigation_response is not None
    assert result.investigation_response.decision == InvestigationDecision.INVESTIGATE
    assert result.investigation_response.rationale == parsed_response["rationale"]
    assert result.error is None


def test_process_model_response_returns_investigation_response_from_json_content() -> None:
    response = AIMessage(
        content=(
            '{"decision": "INVESTIGATE", '
            '"rationale": "Additional evidence is required to evaluate the possible causes."}'
        )
    )

    result = process_model_response(response)

    assert result.response_type == ModelResponseType.INVESTIGATION_RESPONSE
    assert result.investigation_response is not None
    assert result.investigation_response.decision == InvestigationDecision.INVESTIGATE
    assert result.tool_calls == []
    assert result.error is None


def test_process_model_response_rejects_invalid_tool_calls() -> None:
    response = AIMessage(
        content="",
        invalid_tool_calls=[
            {
                "name": "search_api_gateway_logs",
                "args": "{invalid-json}",
                "id": "call_123",
                "error": "Unable to parse tool arguments.",
                "type": "invalid_tool_call",
            }
        ],
    )

    result = process_model_response(response)

    assert result.response_type == ModelResponseType.INVALID_RESPONSE
    assert result.tool_calls == []
    assert result.investigation_response is None
    assert result.error == "Model returned invalid tool calls."


def test_process_model_response_rejects_invalid_tool_calls_even_with_valid_tool_calls() -> None:
    response = AIMessage(
        content="",
        tool_calls=[
            {
                "name": "search_api_gateway_logs",
                "args": {"correlation_id": "REQ-123"},
                "id": "call_123",
                "type": "tool_call",
            }
        ],
        invalid_tool_calls=[
            {
                "name": "search_monitoring",
                "args": "{invalid-json}",
                "id": "call_456",
                "error": "Unable to parse tool arguments.",
                "type": "invalid_tool_call",
            }
        ],
    )

    result = process_model_response(response)

    assert result.response_type == ModelResponseType.INVALID_RESPONSE
    assert result.tool_calls == []
    assert result.investigation_response is None


def test_process_model_response_prioritizes_tool_calls_over_parsed_response() -> None:
    tool_call = {
        "name": "search_api_gateway_logs",
        "args": {"correlation_id": "REQ-123"},
        "id": "call_123",
        "type": "tool_call",
    }
    response = AIMessage(
        content="",
        tool_calls=[tool_call],
        additional_kwargs={"parsed": create_valid_investigation_response()},
    )

    result = process_model_response(response)

    assert result.response_type == ModelResponseType.TOOL_CALLS
    assert result.tool_calls == [tool_call]
    assert result.investigation_response is None


def test_process_model_response_rejects_invalid_parsed_response() -> None:
    parsed_response = {
        "decision": "INVALID_DECISION",
        "rationale": "Testing invalid decision.",
    }
    response = AIMessage(
        content="",
        additional_kwargs={"parsed": parsed_response},
    )

    result = process_model_response(response)

    assert result.response_type == ModelResponseType.INVALID_RESPONSE
    assert result.investigation_response is None
    assert result.error is not None


def test_process_model_response_rejects_malformed_json_content() -> None:
    response = AIMessage(content='{"decision": "INVESTIGATE", invalid-json}')

    result = process_model_response(response)

    assert result.response_type == ModelResponseType.INVALID_RESPONSE
    assert result.investigation_response is None
    assert result.error is not None


def test_process_model_response_rejects_invalid_json_schema_content() -> None:
    response = AIMessage(
        content=('{"decision": "INVALID_DECISION", "rationale": "Testing invalid decision."}')
    )

    result = process_model_response(response)

    assert result.response_type == ModelResponseType.INVALID_RESPONSE
    assert result.investigation_response is None
    assert result.error is not None


def test_process_model_response_rejects_empty_content() -> None:
    response = AIMessage(content="")

    result = process_model_response(response)

    assert result.response_type == ModelResponseType.INVALID_RESPONSE
    assert result.tool_calls == []
    assert result.investigation_response is None
    assert result.error == "Model returned an empty or unsupported response."


def test_process_model_response_rejects_unsupported_content_blocks() -> None:
    response = AIMessage(content=[{"type": "text", "text": "Unsupported response format."}])

    result = process_model_response(response)

    assert result.response_type == ModelResponseType.INVALID_RESPONSE
    assert result.investigation_response is None
    assert result.error == "Model returned an empty or unsupported response."
