# pydantic model to define the application health response contract

from typing import Literal

from pydantic import AwareDatetime, BaseModel

from .common import HealthCheckResult, HealthStatus

# define possible application being in scope of this solution
ApplicationType = Literal["API_GATEWAY", "INTEGRATION_SERVER", "BACKEND_APPLICATION"]


# define application health details
class ApplicationHealthResponse(BaseModel):
    application_id: str
    application_name: str
    application_type: ApplicationType
    environment: str
    status: HealthStatus
    checks: dict[str, HealthCheckResult]
    observed_at: AwareDatetime
