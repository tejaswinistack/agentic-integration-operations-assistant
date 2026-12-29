from langgraph.runtime import Runtime

from aioa.llm.reasoning.response_processor import ModelResponseType
from aioa.workflow.common.evidence_summary import build_evidence_summary
from aioa.workflow.investigation_runtime_context import InvestigationRuntimeContext
from aioa.workflow.investigation_state import EvidenceSummary, InvestigationState


# this node is called if model respons with tool execution calls
def tool_execution_node(
    state: InvestigationState,
    runtime: Runtime[InvestigationRuntimeContext],
) -> dict:

    processed_response = state.get("processed_model_response")

    if processed_response is None:
        raise ValueError("Processed model response is missing from investigation state.")

    # verify that the processed response is actually for tool call
    if processed_response.response_type != ModelResponseType.TOOL_CALLS:
        raise ValueError("Tool execution node received an unsupported response type.")

    # get tool execution instance
    tool_execution_service = runtime.context["tool_execution_service"]

    tool_executions = []
    evidence_summaries: list[EvidenceSummary] = []

    # execute tool for all the tools listed in processed response from llm
    for tool in processed_response.tool_calls:
        tool_execution, evidence = tool_execution_service.execute_tool(
            investigation_id=state["investigation_id"],
            tool_name=tool["name"],
            tool_arguments=tool["args"],
        )

        # collect tool executions
        tool_executions.append(tool_execution)

        # convert returned evidence into compact summary for graph state & llm
        evidence_summaries.extend(build_evidence_summary(evidence) for evidence in evidence)

    return {
        "recent_tool_executions": [
            *state["recent_tool_executions"],
            *tool_executions,
        ],
        "evidence_context": [
            *state["evidence_context"],
            *evidence_summaries,
        ],
    }
