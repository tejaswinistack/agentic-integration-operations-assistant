from typing import Literal

from pydantic import BaseModel

# define possible health status of server/applications
HealthStatus = Literal["UP", "DOWN", "DEGRADED", "UNKNOWN"]


# define health status of individual component of the app.
# eg: server_process, http_listener for Integration platform.
class HealthCheckResult(BaseModel):
    status: HealthStatus
    message: str | None = None
