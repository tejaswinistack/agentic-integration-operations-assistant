from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime

from aioa.llm.reasoning.model_output_schema import InvestigationDecision
from aioa.llm.reasoning.response_processor import ModelResponseType
from aioa.workflow.investigation_runtime_context import InvestigationRuntimeContext
from aioa.workflow.investigation_state import InvestigationState
from aioa.workflow.nodes.invalid_response import invalid_response_node
from aioa.workflow.nodes.investigation_assessment import investigation_assessment_node
from aioa.workflow.nodes.investigation_findings import investigation_findings_node
from aioa.workflow.nodes.reasoning import reasoning_node
from aioa.workflow.nodes.tool_execution import tool_execution_node


def build_graph(
    checkpointer: BaseCheckpointSaver[str],
) -> CompiledStateGraph[
    InvestigationState,
    InvestigationRuntimeContext,
    InvestigationState,
    InvestigationState,
]:

    # initialize graph
    graph = StateGraph(
        state_schema=InvestigationState,
        context_schema=InvestigationRuntimeContext,
    )

    # define conditional routing functions

    # routing logic post reasoning node
    def route_after_reasoning(state: InvestigationState) -> ModelResponseType:

        # get response type based on reasoning node's output
        processed_response = state.get("processed_model_response")

        if processed_response is None:
            raise ValueError("Processed model response is missing from investigation state.")

        # response_type enum will be used as node names in graph to route
        return processed_response.response_type

    # routing logic post tool calling
    def route_after_tool_execution(
        state: InvestigationState, runtime: Runtime[InvestigationRuntimeContext]
    ) -> bool:

        max_iterations = runtime.context["settings"].max_investigation_iterations
        current_iteration = state["iteration_count"]

        return current_iteration < max_iterations

    # routing after investigation findings node
    def route_after_findings(
        state: InvestigationState, runtime: Runtime[InvestigationRuntimeContext]
    ) -> bool:

        processed_response = state.get("processed_model_response")

        if processed_response is None:
            raise ValueError("Processed model response is missing.")

        investigation_response = processed_response.investigation_response

        if investigation_response is None:
            raise ValueError("Investigation response is missing.")

        decision = investigation_response.decision

        max_iterations = runtime.context["settings"].max_investigation_iterations
        current_iteration = state["iteration_count"]

        if decision == InvestigationDecision.COMPLETE:
            return False

        if current_iteration < max_iterations:
            return True

        return False

    # routing after investigation accessment node
    def route_after_assessment(state: InvestigationState) -> ModelResponseType:

        processed_response = state.get("processed_model_response")

        if processed_response is None:
            return ModelResponseType.INVALID_RESPONSE

        if processed_response.response_type != ModelResponseType.INVESTIGATION_RESPONSE:
            return ModelResponseType.INVALID_RESPONSE

        investigation_response = processed_response.investigation_response

        if investigation_response is None:
            return ModelResponseType.INVALID_RESPONSE

        if investigation_response.decision != InvestigationDecision.COMPLETE:
            return ModelResponseType.INVALID_RESPONSE

        return ModelResponseType.INVESTIGATION_RESPONSE

    # add nodes
    graph.add_node("reasoning_node", reasoning_node)
    graph.add_node("tool_execution_node", tool_execution_node)
    graph.add_node("investigation_findings_node", investigation_findings_node)
    graph.add_node("invalid_response_node", invalid_response_node)
    graph.add_node("investigation_assessment_node", investigation_assessment_node)

    # define edges
    graph.add_edge(START, "reasoning_node")
    # after reasoning node
    graph.add_conditional_edges(
        "reasoning_node",
        route_after_reasoning,
        {
            ModelResponseType.TOOL_CALLS: "tool_execution_node",
            ModelResponseType.INVESTIGATION_RESPONSE: "investigation_findings_node",
            ModelResponseType.INVALID_RESPONSE: "invalid_response_node",
        },
    )
    # after tool calling node
    graph.add_conditional_edges(
        "tool_execution_node",
        route_after_tool_execution,
        {
            True: "reasoning_node",
            False: "investigation_assessment_node",
        },
    )
    # after investigation findings node
    graph.add_conditional_edges(
        "investigation_findings_node",
        route_after_findings,
        {
            True: "reasoning_node",
            False: END,
        },
    )
    graph.add_conditional_edges(
        "investigation_assessment_node",
        route_after_assessment,
        {
            ModelResponseType.INVESTIGATION_RESPONSE: "investigation_findings_node",
            ModelResponseType.INVALID_RESPONSE: "invalid_response_node",
        },
    )
    graph.add_edge("invalid_response_node", END)

    # define graph builder
    compiled_graph = graph.compile(checkpointer=checkpointer)

    return compiled_graph
