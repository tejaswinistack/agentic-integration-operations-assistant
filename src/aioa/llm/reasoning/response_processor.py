import json
from enum import StrEnum

from langchain_core.messages import AIMessage
from langchain_core.messages.tool import ToolCall
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from aioa.llm.reasoning.model_output_schema import InvestigationResponse


class ModelResponseType(StrEnum):
    TOOL_CALLS = "TOOL_CALLS"
    INVESTIGATION_RESPONSE = "INVESTIGATION_RESPONSE"
    INVALID_RESPONSE = "INVALID_RESPONSE"


class ProcessedModelResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    response_type: ModelResponseType
    tool_calls: list[ToolCall] = Field(default_factory=list)
    investigation_response: InvestigationResponse | None = None
    error: str | None = None


def process_model_response(response: AIMessage) -> ProcessedModelResponse:

    # model returned invalid tool call
    if response.invalid_tool_calls:
        return ProcessedModelResponse(
            response_type=ModelResponseType.INVALID_RESPONSE,
            error="Model returned invalid tool calls.",
        )

    # model returned valid tool calls
    if response.tool_calls:
        return ProcessedModelResponse(
            response_type=ModelResponseType.TOOL_CALLS,
            tool_calls=response.tool_calls,
        )

    # llm can send investigation response content in 2 ways
    # 1. as part of response.additional_kwargs
    # 2. as part of response.content
    parsed = response.additional_kwargs.get("parsed")

    # model returns structured investigation response in response.additional_kwargs
    if parsed is not None:
        try:
            # validate the model response content with pydantic
            investigation_response = InvestigationResponse.model_validate(parsed)
            return ProcessedModelResponse(
                response_type=ModelResponseType.INVESTIGATION_RESPONSE,
                investigation_response=investigation_response,
            )

        except (ValidationError, json.JSONDecodeError) as error:
            return ProcessedModelResponse(
                response_type=ModelResponseType.INVALID_RESPONSE,
                error=str(error),
            )

    # model returns structured investigation response in response.content
    if isinstance(response.content, str) and response.content.strip():
        try:
            # validate the model response content with pydantic
            investigation_response = InvestigationResponse.model_validate_json(response.content)
            return ProcessedModelResponse(
                response_type=ModelResponseType.INVESTIGATION_RESPONSE,
                investigation_response=investigation_response,
            )

        except (ValidationError, json.JSONDecodeError) as error:
            return ProcessedModelResponse(
                response_type=ModelResponseType.INVALID_RESPONSE,
                error=str(error),
            )

    # No valid tool calls or structured investigation response.
    return ProcessedModelResponse(
        response_type=ModelResponseType.INVALID_RESPONSE,
        error="Model returned an empty or unsupported response.",
    )
