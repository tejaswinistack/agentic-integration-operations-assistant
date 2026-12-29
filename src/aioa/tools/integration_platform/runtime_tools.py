import json
from datetime import UTC, datetime

from langchain.tools import tool
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from aioa.evidence_sources.integration_platform.integration_server_runtime_source import (
    search_integration_server_runtime_logs as retrieve_integration_server_runtime_logs,
)


class SearchIntegrationServerRuntimeLogsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: str | None = Field(
        default=None,
        description=(
            "Filter runtime logs by exact log severity level, "
            "such as INFO, WARN, or ERROR. Matching is case-sensitive."
        ),
    )

    thread: str | None = Field(
        default=None,
        description=(
            "Filter runtime logs by the exact execution thread name. Matching is case-sensitive."
        ),
    )

    logger_contains: str | None = Field(
        default=None,
        description="Return logs whose logger name contains this text. Matching is case-sensitive.",
    )

    message_contains: str | None = Field(
        default=None,
        description="Return logs whose message contains this text. Matching is case-sensitive.",
    )

    msg_id: str | None = Field(
        default=None,
        description=(
            "Filter runtime logs by the exact integration message ID "
            "extracted from a msg_id= marker in the log message. "
            "Matching is case-sensitive."
        ),
    )

    business_ref: str | None = Field(
        default=None,
        description=(
            "Filter runtime logs by the exact business reference "
            "extracted from a business_ref= marker in the log message. "
            "Matching is case-sensitive."
        ),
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
        description="Maximum number of matching runtime log records to return."
        " Must be between 1 and 100.",
    )


@tool(
    "search_integration_server_runtime_logs",
    args_schema=SearchIntegrationServerRuntimeLogsInput,
)
def search_integration_server_runtime_logs(
    level: str | None = None,
    thread: str | None = None,
    logger_contains: str | None = None,
    message_contains: str | None = None,
    msg_id: str | None = None,
    business_ref: str | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    limit: int = 20,
) -> str:
    """Search Integration Server runtime logs for runtime errors,
    warnings, execution details, and message-level correlation evidence.

    Use this tool when investigating Integration Server runtime behaviour,
    runtime exceptions, execution threads, or correlating runtime events
    with an integration message ID or business reference.
    """
    records = retrieve_integration_server_runtime_logs(
        level=level,
        thread=thread,
        logger_contains=logger_contains,
        message_contains=message_contains,
        msg_id=msg_id,
        business_ref=business_ref,
        start_time=start_time,
        end_time=end_time,
        limit=limit,
    )

    return json.dumps(
        {
            "source": "integration_platform.runtime_logs",
            "retrieval_status": "SUCCESS",
            "retrieved_at": datetime.now(UTC).isoformat(),
            "count": len(records),
            "records": records,
        },
        ensure_ascii=False,
    )
