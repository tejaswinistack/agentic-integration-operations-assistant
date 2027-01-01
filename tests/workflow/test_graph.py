from typing import Any, cast
from uuid import uuid4

import pytest
from langchain_core.messages import AIMessage
from langchain_core.messages.tool import ToolCall
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.runtime import Runtime

from aioa.domain.incident import IncidentContext
from aioa.domain.investigation import InvestigationOutcome
from aioa.llm.reasoning.model_output_schema import (
    InvestigationDecision,
    InvestigationResponse,
)
from aioa.llm.reasoning.response_processor import (
    ModelResponseType,
    ProcessedModelResponse,
)
from aioa.workflow import graph as graph_module
from aioa.workflow.investigation_runtime_context import (
    InvestigationRuntimeContext,
)
from aioa.workflow.investigation_state import InvestigationState


@pytest.fixture
def initial_state() -> InvestigationState:
    incident_context: IncidentContext = {
        "description": "Intermittent API failures.",
        "source_application": "Orders API",
        "reference_id": "INC-TEST-001",
        "api_name": "CreateOrder",
        "api_endpoint": "/api/orders",
        "affected_systems": ["API Gateway", "Integration Server"],
    }

    return cast(
        InvestigationState,
        {
            "investigation_id": uuid4(),
            "incident_context": incident_context,
            "evidence_context": [],
            "hypotheses": [],
            "hypothesis_evidence_link": [],
            "investigation_gaps": ["Root cause not established"],
            "recent_tool_executions": [],
            "iteration_count": 3,
        },
    )


@pytest.fixture
def runtime_context() -> InvestigationRuntimeContext:
    # Graph tests mock all nodes, so only the settings are required.
    return cast(
        InvestigationRuntimeContext,
        {
            "settings": cast(
                Any,
                type(
                    "TestSettings",
                    (),
                    {"max_investigation_iterations": 3},
                )(),
            )
        },
    )


def make_investigation_response(
    decision: InvestigationDecision,
) -> ProcessedModelResponse:
    response = InvestigationResponse(
        decision=decision,
        rationale="Assessment based on the available investigation evidence.",
        investigation_gaps=(
            ["Root cause remains unconfirmed"]
            if decision == InvestigationDecision.COMPLETE
            else ["Additional evidence is required"]
        ),
        final_findings=(
            "The available evidence was assessed, but the root cause "
            "could not be conclusively established."
            if decision == InvestigationDecision.COMPLETE
            else None
        ),
        investigation_outcome=(
            InvestigationOutcome.INCONCLUSIVE
            if decision == InvestigationDecision.COMPLETE
            else None
        ),
    )

    return ProcessedModelResponse(
        response_type=ModelResponseType.INVESTIGATION_RESPONSE,
        investigation_response=response,
    )


def make_tool_call_response() -> ProcessedModelResponse:
    tool_call: ToolCall = {
        "name": "get_application_health",
        "args": {},
        "id": "tool-call-1",
        "type": "tool_call",
    }

    return ProcessedModelResponse(
        response_type=ModelResponseType.TOOL_CALLS,
        tool_calls=[tool_call],
    )


def make_invalid_response() -> ProcessedModelResponse:
    return ProcessedModelResponse(
        response_type=ModelResponseType.INVALID_RESPONSE,
        error="Invalid assessment response.",
    )


def test_final_tool_execution_invokes_assessment_then_findings(
    monkeypatch: pytest.MonkeyPatch,
    initial_state: InvestigationState,
    runtime_context: InvestigationRuntimeContext,
) -> None:
    """Final tool execution must trigger assessment and findings."""

    executed_nodes: list[str] = []

    def mock_reasoning_node(
        state: InvestigationState,
        runtime: Runtime[InvestigationRuntimeContext],
    ) -> dict[str, Any]:
        executed_nodes.append("reasoning")
        return {
            "processed_model_response": make_tool_call_response(),
            "model_response": AIMessage(content="Tool call requested"),
        }

    def mock_tool_execution_node(
        state: InvestigationState,
        runtime: Runtime[InvestigationRuntimeContext],
    ) -> dict[str, Any]:
        executed_nodes.append("tool_execution")
        return {}

    def mock_assessment_node(
        state: InvestigationState,
        runtime: Runtime[InvestigationRuntimeContext],
    ) -> dict[str, Any]:
        executed_nodes.append("assessment")
        return {
            "processed_model_response": make_investigation_response(InvestigationDecision.COMPLETE),
            "model_response": AIMessage(content="Final assessment"),
        }

    def mock_findings_node(
        state: InvestigationState,
        runtime: Runtime[InvestigationRuntimeContext],
    ) -> dict[str, Any]:
        executed_nodes.append("findings")
        return {
            "final_findings": "Final assessment persisted.",
            "investigation_outcome": InvestigationOutcome.INCONCLUSIVE,
        }

    def mock_invalid_response_node(
        state: InvestigationState,
        runtime: Runtime[InvestigationRuntimeContext],
    ) -> dict[str, Any]:
        executed_nodes.append("invalid_response")
        return {}

    monkeypatch.setattr(graph_module, "reasoning_node", mock_reasoning_node)
    monkeypatch.setattr(graph_module, "tool_execution_node", mock_tool_execution_node)
    monkeypatch.setattr(
        graph_module,
        "investigation_assessment_node",
        mock_assessment_node,
    )
    monkeypatch.setattr(
        graph_module,
        "investigation_findings_node",
        mock_findings_node,
    )
    monkeypatch.setattr(
        graph_module,
        "invalid_response_node",
        mock_invalid_response_node,
    )

    compiled_graph = graph_module.build_graph(checkpointer=InMemorySaver())

    config: RunnableConfig = {"configurable": {"thread_id": str(initial_state["investigation_id"])}}

    result = compiled_graph.invoke(
        initial_state,
        config=config,
        context=runtime_context,
    )

    assert executed_nodes == [
        "reasoning",
        "tool_execution",
        "assessment",
        "findings",
    ]

    assert result["final_findings"] == "Final assessment persisted."
    assert result["investigation_outcome"] == (InvestigationOutcome.INCONCLUSIVE)


def test_invalid_assessment_response_routes_to_invalid_response_node(
    monkeypatch: pytest.MonkeyPatch,
    initial_state: InvestigationState,
    runtime_context: InvestigationRuntimeContext,
) -> None:
    """Invalid terminal assessment must not reach findings."""

    executed_nodes: list[str] = []

    def mock_reasoning_node(
        state: InvestigationState,
        runtime: Runtime[InvestigationRuntimeContext],
    ) -> dict[str, Any]:
        executed_nodes.append("reasoning")
        return {
            "processed_model_response": make_tool_call_response(),
            "model_response": AIMessage(content="Tool call requested"),
        }

    def mock_tool_execution_node(
        state: InvestigationState,
        runtime: Runtime[InvestigationRuntimeContext],
    ) -> dict[str, Any]:
        executed_nodes.append("tool_execution")
        return {}

    def mock_assessment_node(
        state: InvestigationState,
        runtime: Runtime[InvestigationRuntimeContext],
    ) -> dict[str, Any]:
        executed_nodes.append("assessment")
        return {
            "processed_model_response": make_invalid_response(),
            "model_response": AIMessage(content="Invalid assessment"),
        }

    def mock_findings_node(
        state: InvestigationState,
        runtime: Runtime[InvestigationRuntimeContext],
    ) -> dict[str, Any]:
        executed_nodes.append("findings")
        return {}

    def mock_invalid_response_node(
        state: InvestigationState,
        runtime: Runtime[InvestigationRuntimeContext],
    ) -> dict[str, Any]:
        executed_nodes.append("invalid_response")
        return {"failure_reason": "Invalid assessment response."}

    monkeypatch.setattr(graph_module, "reasoning_node", mock_reasoning_node)
    monkeypatch.setattr(graph_module, "tool_execution_node", mock_tool_execution_node)
    monkeypatch.setattr(
        graph_module,
        "investigation_assessment_node",
        mock_assessment_node,
    )
    monkeypatch.setattr(
        graph_module,
        "investigation_findings_node",
        mock_findings_node,
    )
    monkeypatch.setattr(
        graph_module,
        "invalid_response_node",
        mock_invalid_response_node,
    )

    config: RunnableConfig = {"configurable": {"thread_id": str(initial_state["investigation_id"])}}
    compiled_graph = graph_module.build_graph(checkpointer=InMemorySaver())

    result = compiled_graph.invoke(
        initial_state,
        config=config,
        context=runtime_context,
    )

    assert executed_nodes == [
        "reasoning",
        "tool_execution",
        "assessment",
        "invalid_response",
    ]

    assert "findings" not in executed_nodes
    assert result["failure_reason"] == "Invalid assessment response."


def test_findings_at_iteration_limit_terminate_without_assessment(
    monkeypatch: pytest.MonkeyPatch,
    initial_state: InvestigationState,
    runtime_context: InvestigationRuntimeContext,
) -> None:
    """Non-COMPLETE findings at the limit must terminate directly."""

    executed_nodes: list[str] = []

    def mock_reasoning_node(
        state: InvestigationState,
        runtime: Runtime[InvestigationRuntimeContext],
    ) -> dict[str, Any]:
        executed_nodes.append("reasoning")
        return {
            "processed_model_response": make_investigation_response(
                InvestigationDecision.CONTINUE_ASSESSMENT
            ),
            "model_response": AIMessage(content="Continue assessment"),
        }

    def mock_tool_execution_node(
        state: InvestigationState,
        runtime: Runtime[InvestigationRuntimeContext],
    ) -> dict[str, Any]:
        executed_nodes.append("tool_execution")
        return {}

    def mock_assessment_node(
        state: InvestigationState,
        runtime: Runtime[InvestigationRuntimeContext],
    ) -> dict[str, Any]:
        executed_nodes.append("assessment")
        return {}

    def mock_findings_node(
        state: InvestigationState,
        runtime: Runtime[InvestigationRuntimeContext],
    ) -> dict[str, Any]:
        executed_nodes.append("findings")
        return {}

    def mock_invalid_response_node(
        state: InvestigationState,
        runtime: Runtime[InvestigationRuntimeContext],
    ) -> dict[str, Any]:
        executed_nodes.append("invalid_response")
        return {}

    monkeypatch.setattr(graph_module, "reasoning_node", mock_reasoning_node)
    monkeypatch.setattr(graph_module, "tool_execution_node", mock_tool_execution_node)
    monkeypatch.setattr(
        graph_module,
        "investigation_assessment_node",
        mock_assessment_node,
    )
    monkeypatch.setattr(
        graph_module,
        "investigation_findings_node",
        mock_findings_node,
    )
    monkeypatch.setattr(
        graph_module,
        "invalid_response_node",
        mock_invalid_response_node,
    )

    config: RunnableConfig = {"configurable": {"thread_id": str(initial_state["investigation_id"])}}

    compiled_graph = graph_module.build_graph(checkpointer=InMemorySaver())

    compiled_graph.invoke(
        initial_state,
        config=config,
        context=runtime_context,
    )

    assert executed_nodes == [
        "reasoning",
        "findings",
    ]

    assert "assessment" not in executed_nodes
    assert "tool_execution" not in executed_nodes
