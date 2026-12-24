from langgraph.runtime import Runtime

from aioa.workflow.investigation_runtime_context import InvestigationRuntimeContext
from aioa.workflow.investigation_state import InvestigationState


def reasoning_node(
    state: InvestigationState, runtime: Runtime[InvestigationRuntimeContext]
) -> dict:
    runtime.context["llm"]
