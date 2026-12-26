from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from aioa.workflow.investigation_runtime_context import InvestigationRuntimeContext
from aioa.workflow.investigation_state import InvestigationState
from aioa.workflow.nodes.reasoning import reasoning_node


def build_graph() -> CompiledStateGraph[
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

    # add nodes
    graph.add_node("reasoning_node", reasoning_node)

    # define edges
    graph.add_edge(START, "reasoning_node")
    graph.add_edge("reasoning_node", END)

    # define graph builder
    compiled_graph = graph.compile()

    return compiled_graph
