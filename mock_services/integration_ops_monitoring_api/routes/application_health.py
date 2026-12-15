# This service routes the incoming api req to fetch specific scenario's mock response payload

# The requester supplies application_id and target environment through the API request.
# AIOA_MONITORING_SCENARIO is supplied when starting the API process
# based on this, service selects which mock scenario to process


from fastapi import APIRouter, HTTPException, Query

# response pydantic
from mock_services.integration_ops_monitoring_api.schemas.application_health import (
    ApplicationHealthResponse,
)

# to fetch scenario specific mock response payload
from mock_services.integration_ops_monitoring_api.services.scenario_data_provider import (
    get_application_health,
)

# define the API router with url prefix
router = APIRouter(
    prefix="/api/v1/applications",
)


# defining the get operator endpoint for application health monitoring
# retrives health details for given app and envi
@router.get(
    "/{application_id}/health",
    response_model=ApplicationHealthResponse,
)
def read_application_health(
    application_id: str,
    environment: str = Query(default="prod"),
) -> ApplicationHealthResponse:

    health = get_application_health(
        application_id=application_id,
        environment=environment,
    )

    if health is None:
        raise HTTPException(
            status_code=404,
            detail=(
                f"No health information found for "
                f"application '{application_id}' "
                f"in environment '{environment}'"
            ),
        )

    return ApplicationHealthResponse(**health)
