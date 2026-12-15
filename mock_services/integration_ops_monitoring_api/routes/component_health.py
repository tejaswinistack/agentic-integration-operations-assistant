# This service routes the incoming api req to fetch specific scenario's mock response payload

# The requester supplies component_id and target environment through the API request.
# AIOA_MONITORING_SCENARIO is supplied when starting the API process
# based on this, service selects which mock scenario to process


from fastapi import APIRouter, HTTPException, Query

# response pydantic
from mock_services.integration_ops_monitoring_api.schemas.component_health import (
    ComponentHealthResponse,
)

# to fetch scenario specific mock response payload
from mock_services.integration_ops_monitoring_api.services.scenario_data_provider import (
    get_component_health,
)

# define the API router with url prefix
router = APIRouter(
    prefix="/api/v1/components",
)


# defining the get operator endpoint for component health monitoring
# retrives health details for given app and envi
@router.get(
    "/{component_id}/status",
    response_model=ComponentHealthResponse,
)
def read_component_health(
    component_id: str,
    environment: str = Query(default="prod"),
) -> ComponentHealthResponse:

    health = get_component_health(
        component_id=component_id,
        environment=environment,
    )

    if health is None:
        raise HTTPException(
            status_code=404,
            detail=(
                f"No health information found for "
                f"component '{component_id}' "
                f"in environment '{environment}'"
            ),
        )

    return ComponentHealthResponse(**health)
