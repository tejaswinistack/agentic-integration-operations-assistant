from aioa.llm.reasoning.response_processor import ModelResponseType
from aioa.workflow.investigation_state import InvestigationState


def invalid_response_node(
    state: InvestigationState,
) -> dict:

    processed_response = state.get("processed_model_response")

    if processed_response is None:
        raise ValueError("Processed model response is missing from investigation state.")

    # verify that the processed response is invalid
    if processed_response.response_type != ModelResponseType.INVALID_RESPONSE:
        raise ValueError("Invalid response node received an unsupported response type.")

    if not processed_response.error:
        raise ValueError("Invalid model response does not contain an error reason.")

    return {"failure_reason": processed_response.error}
