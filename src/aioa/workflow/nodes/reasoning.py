from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.runtime import Runtime

from aioa.llm.reasoning.model_input_context import build_investigation_context
from aioa.llm.reasoning.model_output_schema import InvestigationResponse
from aioa.llm.reasoning.response_processor import process_model_response
from aioa.prompts.reasoning import build_reasoning_system_prompt
from aioa.tools.registry import get_tool_registry
from aioa.workflow.investigation_runtime_context import InvestigationRuntimeContext
from aioa.workflow.investigation_state import InvestigationState


def reasoning_node(
    state: InvestigationState, runtime: Runtime[InvestigationRuntimeContext]
) -> dict:

    # get all the details needed to make llm call

    llm = runtime.context["llm"]
    iteration_count = state["iteration_count"] + 1

    # state with incremented iteration count
    state_with_updated_iteration: InvestigationState = {
        **state,
        "iteration_count": iteration_count,
    }

    # build the current investigation context
    investigation_context = build_investigation_context(state_with_updated_iteration)

    # construct the messages for llm
    messages = [
        SystemMessage(content=build_reasoning_system_prompt()),
        HumanMessage(content=investigation_context),
    ]

    # retrive registered tols
    tools = list(get_tool_registry().values())

    # Bind tools and structured investigation response
    llm_with_tools = llm.bind_tools(
        tools=tools, response_format=InvestigationResponse, parallel_tool_calls=True
    )

    # invoke llm
    response = llm_with_tools.invoke(messages)
    processed_response = process_model_response(response)

    return {
        "iteration_count": iteration_count,
        "model_response": response,
        "processed_model_response": processed_response,
    }
