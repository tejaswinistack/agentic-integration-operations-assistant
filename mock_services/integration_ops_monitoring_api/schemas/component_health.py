# pydantic model to define the component health response contract

from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel

from .common import HealthCheckResult, HealthStatus

# define possible component being in scope of this solution
ComponentType = Literal["DATABASE_CONNECTION", "MQ_CONNECTION_ALIAS", "PUBSUB_TRIGGER"]


# define component health details
class ComponentHealthResponse(BaseModel):
    component_id: str
    component_name: str
    component_type: ComponentType
    environment: str
    application_id: str
    status: HealthStatus
    checks: dict[str, HealthCheckResult]
    details: dict[str, Any]
    observed_at: AwareDatetime
