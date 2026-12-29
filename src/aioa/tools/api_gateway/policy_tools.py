import json
from datetime import UTC, datetime

from langchain.tools import tool
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from aioa.evidence_sources.api_gateway.policy_log_source import (
    search_gateway_policy_logs as retrieve_policy_logs,
)


# Pydantic with request fields to retrive API gateway policy and security related logs
class SearchGatewayPolicyLogsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    msg_id: str | None = Field(
        default=None,
        description="Exact message or correlation ID.",
    )

    business_ref: str | None = Field(
        default=None,
        description="Exact business transaction reference, such as PAY-109.",
    )

    application_name: str | None = Field(
        default=None,
        description="Exact calling application name, such as billing-agent.",
    )

    policy_type: str | None = Field(
        default=None,
        description="Policy type, such as OAuthV2, VerifyAPIKey, Quota or SpikeArrest.",
    )

    policy_name: str | None = Field(
        default=None,
        description="Exact API Gateway policy name.",
    )

    outcome: str | None = Field(
        default=None,
        description="Policy execution outcome, such as ALLOW, DENY or WARN.",
    )

    error_code: str | None = Field(
        default=None,
        description="Exact policy error code, such as oauth.v2.InvalidAccessToken.",
    )

    client_ip: str | None = Field(
        default=None,
        description="Exact client IP address.",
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
        description="Maximum number of policy records to return.",
    )


# define tool with request pydantic to fetch matching logs from evidence source API gateway
@tool(
    "search_gateway_policy_logs",
    args_schema=SearchGatewayPolicyLogsInput,
)
def search_gateway_policy_logs(
    msg_id: str | None = None,
    business_ref: str | None = None,
    application_name: str | None = None,
    policy_type: str | None = None,
    policy_name: str | None = None,
    outcome: str | None = None,
    error_code: str | None = None,
    client_ip: str | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    limit: int = 20,
) -> str:
    """
    Search API Gateway policy and security execution logs.

    Use this tool to investigate authentication, authorization,
    API key validation, OAuth token validation, quotas,
    rate limiting and request validation outcomes.

    Multiple supplied filters are combined using AND logic.
    Unspecified filters are ignored.

    This tool retrieves evidence and does not diagnose
    the root cause of an incident.
    """
    records = retrieve_policy_logs(
        msg_id=msg_id,
        business_ref=business_ref,
        application_name=application_name,
        policy_type=policy_type,
        policy_name=policy_name,
        outcome=outcome,
        error_code=error_code,
        client_ip=client_ip,
        start_time=start_time,
        end_time=end_time,
        limit=limit,
    )

    return json.dumps(
        {
            "source": "api_gateway.policy_logs",
            "retrieval_status": "SUCCESS",
            "retrieved_at": datetime.now(UTC).isoformat(),
            "count": len(records),
            "records": records,
        },
        ensure_ascii=False,
    )
