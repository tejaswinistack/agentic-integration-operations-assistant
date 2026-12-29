import json
from datetime import UTC, datetime

from langchain.tools import tool
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from aioa.evidence_sources.integration_platform.integration_app_log_source import (
    search_integration_app_logs as retrieve_integration_app_logs,
)


# Pydantic with request fields to get Integration Platform application logs.
class SearchIntegrationAppLogsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    msg_id: str | None = Field(
        default=None,
        description="Filter logs by the message ID associated with the integration transaction.",
    )

    business_ref: str | None = Field(
        default=None,
        description="Filter logs by the business reference associated with the transaction.",
    )

    host: str | None = Field(
        default=None,
        description="Filter logs by the Integration Platform host that generated the log entry.",
    )

    application_name: str | None = Field(
        default=None,
        description="Filter logs by the application name recorded in the log field 'app'.",
    )

    service: str | None = Field(
        default=None,
        description="Filter logs by the integration service name.",
    )

    stage: str | None = Field(
        default=None,
        description="Filter logs by the integration processing stage recorded in the log.",
    )

    status: str | None = Field(
        default=None,
        description=(
            "Filter logs by the overall integration transaction status "
            "recorded in the status field."
        ),
    )

    service_result_status: str | None = Field(
        default=None,
        description=(
            "Filter logs by the result status or response code recorded "
            "for the integration service execution."
        ),
    )

    backend_system: str | None = Field(
        default=None,
        description="Filter logs by the backend system involved in the integration transaction.",
    )

    backend_status: str | None = Field(
        default=None,
        description=(
            "Filter logs by the status or error code recorded for the "
            "backend interaction. The value may also indicate that the "
            "backend was not called."
        ),
    )

    error_code: str | None = Field(
        default=None,
        description="Filter logs by the error code recorded for an integration failure.",
    )

    client_ip: str | None = Field(
        default=None,
        description="Filter logs by the client IP address associated with the request.",
    )

    error_msg_contains: str | None = Field(
        default=None,
        description="Return logs whose error message contains this text."
        " Matching is case-insensitive.",
    )

    start_time: AwareDatetime | None = Field(
        default=None,
        description=(
            "Optional timezone-aware UTC timestamp in ISO-8601 format. "
            "Example: 2026-12-14T05:00:00Z."
        ),
    )

    end_time: AwareDatetime | None = Field(
        default=None,
        description=(
            "Optional timezone-aware UTC timestamp in ISO-8601 format. "
            "Example: 2026-12-14T06:00:00Z."
        ),
    )

    limit: int = Field(
        default=20,
        ge=1,
        le=100,
        description="Maximum number of matching log records to return. Must be between 1 and 100.",
    )


@tool("search_integration_app_logs", args_schema=SearchIntegrationAppLogsInput)
def search_integration_app_logs(
    msg_id: str | None = None,
    business_ref: str | None = None,
    host: str | None = None,
    application_name: str | None = None,
    service: str | None = None,
    stage: str | None = None,
    status: str | None = None,
    service_result_status: str | None = None,
    backend_system: str | None = None,
    backend_status: str | None = None,
    error_code: str | None = None,
    client_ip: str | None = None,
    error_msg_contains: str | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    limit: int = 20,
) -> str:
    """Search Integration Platform application logs for transaction
    execution details, backend interactions, processing failures,
    and error messages.

    Use this tool when investigating integration application-level
    behaviour or correlating application logs with a message ID
    or business reference.
    """
    records = retrieve_integration_app_logs(
        msg_id=msg_id,
        business_ref=business_ref,
        host=host,
        application_name=application_name,
        service=service,
        stage=stage,
        status=status,
        service_result_status=service_result_status,
        backend_system=backend_system,
        backend_status=backend_status,
        error_code=error_code,
        client_ip=client_ip,
        error_msg_contains=error_msg_contains,
        start_time=start_time,
        end_time=end_time,
        limit=limit,
    )

    return json.dumps(
        {
            "source": "integration_platform.application_logs",
            "retrieval_status": "SUCCESS",
            "retrieved_at": datetime.now(UTC).isoformat(),
            "count": len(records),
            "records": records,
        },
        ensure_ascii=False,
    )
