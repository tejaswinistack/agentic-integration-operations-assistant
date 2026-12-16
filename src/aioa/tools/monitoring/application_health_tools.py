import json
from datetime import UTC, datetime

from langchain.tools import tool
from pydantic import BaseModel, ConfigDict, Field

from aioa.tools.monitoring.monitoring_client import (
    MonitoringClientError,
    get_monitoring_client,
)


class GetApplicationHealthInput(BaseModel):
    """Input schema for retrieving enterprise application and platform health."""

    model_config = ConfigDict(extra="forbid")

    application_id: str = Field(
        min_length=1,
        max_length=64,
        pattern=r"^[A-Za-z0-9_-]+$",
        description=(
            "Identifier of the monitored application or platform instance "
            "as registered with the monitoring service. Monitored targets "
            "include API Gateway, Integration Server instances (IS-01, IS-02), "
            "and backend applications such as OMS, SAP, WMS, and TMS. "
            "Application IDs are case-insensitive and will be normalized "
            "to lowercase before making the request."
        ),
    )

    environment: str = Field(
        min_length=1,
        description=(
            "Deployment environment to inspect, such as prod or staging. "
            "This identifies the target environment and is independent "
            "of the monitoring scenario selected when the monitoring "
            "service starts."
        ),
    )


@tool(
    "get_application_health",
    args_schema=GetApplicationHealthInput,
)
def get_application_health(
    application_id: str,
    environment: str,
) -> str:
    """Retrieve availability and health information for enterprise
    applications and integration platform instances.

    Use this tool to check the health of API Gateway, Integration Server
    instances, and backend applications such as OMS, SAP, WMS, and TMS.

    For lower-level dependency health, such as database connections,
    MQ aliases, and Pub/Sub triggers, use the component health tool.

    This tool retrieves monitoring evidence; it does not diagnose
    the cause of an application or platform failure.
    """

    normalized_application_id = application_id.strip().lower()

    endpoint = f"/api/v1/applications/{normalized_application_id}/health"

    checked_at = datetime.now(UTC).isoformat()

    # Retrieve application health evidence from the monitoring API
    try:
        monitoring_data = get_monitoring_client().get_json(
            endpoint,
            params={"environment": environment},
        )

    except MonitoringClientError as exc:
        result = {
            "source": "monitoring.application_health",
            "retrieval_status": exc.retrieval_status,
            "checked_at": checked_at,
            "error": {
                "message": str(exc),
                "status_code": exc.status_code,
            },
        }

    else:
        result = {
            "source": "monitoring.application_health",
            "retrieval_status": "SUCCESS",
            "checked_at": checked_at,
            "data": monitoring_data,
        }

    return json.dumps(result, ensure_ascii=False)
