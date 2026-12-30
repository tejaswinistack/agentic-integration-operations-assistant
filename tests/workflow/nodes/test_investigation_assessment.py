from typing import cast
from unittest.mock import MagicMock
from uuid import uuid4

from langchain_core.messages import AIMessage
from langgraph.runtime import Runtime

from aioa.domain.incident import IncidentContext
from aioa.domain.investigation import InvestigationOutcome
from aioa.llm.reasoning.model_output_schema import (
    InvestigationDecision,
    InvestigationResponse,
)
from aioa.llm.reasoning.response_processor import ModelResponseType
from aioa.prompts.investigation_assessment import (
    build_investigation_assessment_system_prompt,
)
from aioa.workflow.investigation_runtime_context import InvestigationRuntimeContext
from aioa.workflow.investigation_state import InvestigationState
from aioa.workflow.nodes.investigation_assessment import (
    investigation_assessment_node,
)


def test_investigation_assessment_node_returns_processed_response() -> None:
    # Arrange: create the current investigation state.
    incident_context: IncidentContext = {
        "description": "Intermittent HTTP 504 responses.",
        "source_application": "Orders API",
        "reference_id": "PAY-109",
        "api_name": "CreateOrder",
        "api_endpoint": "/api/orders",
        "affected_systems": ["API Gateway", "Integration Server"],
    }

    investigation_state = cast(
        InvestigationState,
        {
            "investigation_id": uuid4(),
            "incident_context": incident_context,
            "evidence_context": [],
            "hypotheses": [],
            "hypothesis_evidence_link": [],
            "investigation_gaps": ["Downstream response time unknown"],
            "recent_tool_executions": [],
            "iteration_count": 3,
        },
    )

    # Arrange: create a valid terminal investigation response.
    investigation_response = InvestigationResponse(
        decision=InvestigationDecision.COMPLETE,
        rationale="The available evidence is insufficient to establish the root cause.",
        final_findings="The root cause could not be established from the available evidence.",
        investigation_outcome=InvestigationOutcome.INCONCLUSIVE,
    )

    ai_message = AIMessage(
        content="",
        additional_kwargs={"parsed": investigation_response},
    )

    # Arrange: mock the LLM and its structured-output binding.
    mock_llm = MagicMock()
    mock_llm_with_tools = MagicMock()

    mock_llm.bind_tools.return_value = mock_llm_with_tools
    mock_llm_with_tools.invoke.return_value = ai_message

    runtime_context = cast(
        InvestigationRuntimeContext,
        {"llm": mock_llm},
    )
    runtime = Runtime(context=runtime_context)

    # Act: execute the assessment node.
    result = investigation_assessment_node(investigation_state, runtime)

    # Assert: verify structured-output binding without tools.
    mock_llm.bind_tools.assert_called_once_with(
        tools=[],
        response_format=InvestigationResponse,
    )

    # Assert: verify LLM invocation.
    mock_llm_with_tools.invoke.assert_called_once()

    messages = mock_llm_with_tools.invoke.call_args.args[0]

    assert messages[0].content == build_investigation_assessment_system_prompt()
    assert "Downstream response time unknown" in messages[1].content

    # Assert: verify response processing.
    assert result["model_response"] == ai_message

    processed_response = result["processed_model_response"]

    assert processed_response.response_type == ModelResponseType.INVESTIGATION_RESPONSE
    assert processed_response.investigation_response == investigation_response

    # Assert: assessment does not increment the investigation iteration.
    assert "iteration_count" not in result
    assert investigation_state["iteration_count"] == 3

    # Assert: only the expected state fields are updated.
    assert set(result.keys()) == {
        "model_response",
        "processed_model_response",
    }
