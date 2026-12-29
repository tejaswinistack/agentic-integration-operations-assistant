import json
from datetime import UTC, datetime

from langchain.tools import tool
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from aioa.evidence_sources.api_gateway.runtime_log_source import (
    search_gateway_runtime_logs as retrieve_runtime_logs,
)


# Pydantic with fields to retrive API gateway runtime related logs
class SearchGatewayRuntimeLogsInput(BaseModel):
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
        description="Exact runtime thread name, such as NIOThread@2.",
    )

    logger_contains: str | None = Field(
        default=None,
        description="Case-sensitive substring to find in the logger name.",
    )

    message_contains: str | None = Field(
        default=None,
        description="Case-sensitive substring to find in the runtime log message.",
    )

    msg_id: str | None = Field(
        default=None,
        description=(
            "Filter runtime logs by the exact message ID extracted "
            "from a msg_id= marker in the log message. "
            "Matching is case-sensitive."
        ),
    )

    business_ref: str | None = Field(
        default=None,
        description=(
            "Filter runtime logs by the exact business transaction "
            "reference extracted from a business_ref= marker in the "
            "log message. Matching is case-sensitive."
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
        description="Maximum number of runtime records to return.",
    )


# define tool with request pydantic to fetch matching logs from evidence source API gateway
@tool(
    "search_gateway_runtime_logs",
    args_schema=SearchGatewayRuntimeLogsInput,
)
def search_gateway_runtime_logs(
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
    """
    Search API Gateway runtime and infrastructure logs.

    Use this tool to investigate gateway runtime errors,
    SSL/TLS handshake failures, target connectivity,
    connection pools, JVM health, garbage collection
    and control-plane communication.

    Use message or correlation IDs to correlate runtime
    events with API transaction records.

    Multiple supplied filters are combined using AND logic.
    Unspecified filters are ignored.

    This tool retrieves operational evidence. It does not
    diagnose the root cause of an incident.
    """
    records = retrieve_runtime_logs(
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
            "source": "api_gateway.runtime_logs",
            "retrieval_status": "SUCCESS",
            "retrieved_at": datetime.now(UTC).isoformat(),
            "count": len(records),
            "records": records,
        },
        ensure_ascii=False,
    )
