from typing import Any, cast
from uuid import uuid4

import pytest
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.runtime import Runtime

from aioa.domain.incident import IncidentContext
from aioa.domain.investigation import InvestigationOutcome
from aioa.llm.reasoning.model_output_schema import InvestigationDecision
from aioa.workflow import graph as graph_module
from aioa.workflow.investigation_runtime_context import (
    InvestigationRuntimeContext,
)
from aioa.workflow.investigation_state import InvestigationState
from tests.workflow.test_graph import (
    make_investigation_response,
    make_tool_call_response,
)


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


def test_checkpoint_persistence(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Any,
    initial_state: InvestigationState,
    runtime_context: InvestigationRuntimeContext,
) -> None:
    """Verify AIOA graph checkpoint persistence across connections."""

    def mock_reasoning_node(
        state: InvestigationState,
        runtime: Runtime[InvestigationRuntimeContext],
    ) -> dict[str, Any]:
        return {
            "processed_model_response": make_tool_call_response(),
            "model_response": AIMessage(content="Tool call requested"),
        }

    def mock_tool_execution_node(
        state: InvestigationState,
        runtime: Runtime[InvestigationRuntimeContext],
    ) -> dict[str, Any]:
        return {}

    def mock_assessment_node(
        state: InvestigationState,
        runtime: Runtime[InvestigationRuntimeContext],
    ) -> dict[str, Any]:
        return {
            "processed_model_response": make_investigation_response(InvestigationDecision.COMPLETE),
            "model_response": AIMessage(content="Final assessment"),
        }

    def mock_findings_node(
        state: InvestigationState,
        runtime: Runtime[InvestigationRuntimeContext],
    ) -> dict[str, Any]:
        return {
            "final_findings": "Final assessment persisted.",
            "investigation_outcome": InvestigationOutcome.INCONCLUSIVE,
        }

    # Replace actual AIOA node implementations with deterministic mocks.
    monkeypatch.setattr(graph_module, "reasoning_node", mock_reasoning_node)
    monkeypatch.setattr(
        graph_module,
        "tool_execution_node",
        mock_tool_execution_node,
    )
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

    checkpoint_db = tmp_path / "checkpoints.db"

    config: RunnableConfig = {"configurable": {"thread_id": str(initial_state["investigation_id"])}}

    # First connection: execute the graph and verify its checkpoint.
    with SqliteSaver.from_conn_string(str(checkpoint_db)) as checkpointer:
        compiled_graph = graph_module.build_graph(checkpointer=checkpointer)

        result = compiled_graph.invoke(
            initial_state,
            config=config,
            context=runtime_context,
        )

        assert result["final_findings"] == "Final assessment persisted."

        snapshot = compiled_graph.get_state(config)

        assert snapshot.values["investigation_id"] == initial_state["investigation_id"]
        assert snapshot.values["final_findings"] == "Final assessment persisted."
        assert snapshot.config["configurable"]["thread_id"] == config["configurable"]["thread_id"]

    # Second connection: verify the checkpoint survived connection closure.
    with SqliteSaver.from_conn_string(str(checkpoint_db)) as checkpointer:
        compiled_graph = graph_module.build_graph(checkpointer=checkpointer)

        restored_snapshot = compiled_graph.get_state(config)

        assert restored_snapshot.values["investigation_id"] == initial_state["investigation_id"]
        assert restored_snapshot.values["final_findings"] == "Final assessment persisted."
        assert restored_snapshot.next == ()
