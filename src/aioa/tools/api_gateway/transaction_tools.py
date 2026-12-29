import json
from datetime import UTC, datetime

from langchain.tools import tool
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from aioa.evidence_sources.api_gateway.transaction_log_source import (
    search_api_transaction_logs as retrieve_transaction_logs,
)


# Pydantic with fields to retrive API gateway transactions related logs
class SearchApiTransactionLogsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    msg_id: str | None = Field(
        default=None,
        description="Exact message or correlation ID to search for.",
    )

    business_ref: str | None = Field(
        default=None,
        description="Exact business transaction reference, such as PAY-109.",
    )

    application_name: str | None = Field(
        default=None,
        description="Exact calling application name, such as billing-agent.",
    )

    api_endpoint: str | None = Field(
        default=None,
        description="Exact API request endpoint path, such as /v2/payments/refund.",
    )

    proxy: str | None = Field(
        default=None,
        description="Exact API Gateway proxy or API name.",
    )

    status: str | None = Field(
        default=None,
        description="HTTP response status code, such as 200, 401, 502 or 504.",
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
        description="Maximum number of matching transaction records to return.",
    )


# define tool with request pydantic to fetch matching logs from evidence source API gateway
@tool(
    "search_api_transaction_logs",
    args_schema=SearchApiTransactionLogsInput,
)
def search_api_transaction_logs(
    msg_id: str | None = None,
    business_ref: str | None = None,
    application_name: str | None = None,
    api_endpoint: str | None = None,
    proxy: str | None = None,
    status: str | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    limit: int = 20,
) -> str:
    """
    Search API Gateway transaction logs for request and response activity.

    Use this tool to investigate API requests, HTTP failures, response
    latency, calling applications, target endpoints and transaction
    correlation IDs.

    Multiple supplied filters are combined using AND logic.
    Unspecified filters are ignored.

    This tool retrieves operational evidence. It does not diagnose
    the root cause of an incident.
    """
    records = retrieve_transaction_logs(
        msg_id=msg_id,
        business_ref=business_ref,
        application_name=application_name,
        api_endpoint=api_endpoint,
        proxy=proxy,
        status=status,
        start_time=start_time,
        end_time=end_time,
        limit=limit,
    )

    return json.dumps(
        {
            "source": "api_gateway.transaction_logs",
            "retrieval_status": "SUCCESS",
            "retrieved_at": datetime.now(UTC).isoformat(),
            "count": len(records),
            "records": records,
        },
        ensure_ascii=False,
    )
