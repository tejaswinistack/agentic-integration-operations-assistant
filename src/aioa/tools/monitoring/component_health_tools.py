import json
from datetime import UTC, datetime

from langchain.tools import tool
from pydantic import BaseModel, ConfigDict, Field

from aioa.tools.monitoring.monitoring_client import (
    MonitoringClientError,
    get_monitoring_client,
)


class GetComponentHealthInput(BaseModel):
    """Input schema for retrieving infrastructure component and dependency health."""

    model_config = ConfigDict(extra="forbid")

    component_id: str = Field(
        min_length=1,
        max_length=64,
        pattern=r"^[A-Za-z0-9_-]+$",
        description=(
            "Identifier of the monitored infrastructure component or dependency. "
            "Supported components include database connections (db-oms-primary, "
            "db-sap-primary), MQ aliases (mq-orders-outbound, mq-sap-inbound), "
            "and Pub/Sub triggers (pubsub-orders-trigger, "
            "pubsub-inventory-trigger). Component IDs are case-insensitive "
            "and will be normalized to lowercase before making the request."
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
    "get_component_health",
    args_schema=GetComponentHealthInput,
)
def get_component_health(
    component_id: str,
    environment: str,
) -> str:
    """Retrieve health observations for enterprise infrastructure components
    and application dependencies.

    Use this tool to investigate database connection health, including
    connection pools, MQ alias availability, and Pub/Sub trigger status
    in a specified deployment environment.

    For overall API Gateway availability, Integration Server availability,
    or backend application health, use the application health tool.

    This tool retrieves monitoring evidence; it does not diagnose
    the cause of a component or dependency failure.
    """

    normalized_component_id = component_id.strip().lower()
    normalized_environment = environment.strip().lower()

    endpoint = f"/api/v1/components/{normalized_component_id}/status"

    checked_at = datetime.now(UTC).isoformat()

    # Retrieve component health evidence from the monitoring API
    try:
        monitoring_data = get_monitoring_client().get_json(
            endpoint,
            params={"environment": normalized_environment},
        )

    except MonitoringClientError as exc:
        result = {
            "source": "monitoring.component_health",
            "retrieval_status": exc.retrieval_status,
            "checked_at": checked_at,
            "error": {
                "message": str(exc),
                "status_code": exc.status_code,
            },
        }

    else:
        result = {
            "source": "monitoring.component_health",
            "retrieval_status": "SUCCESS",
            "checked_at": checked_at,
            "data": monitoring_data,
        }

    return json.dumps(result, ensure_ascii=False)
