from fastapi import FastAPI

from mock_services.integration_ops_monitoring_api.routes.application_health import (
    router as application_health_router,
)
from mock_services.integration_ops_monitoring_api.routes.component_health import (
    router as component_health_router,
)

app = FastAPI(
    title="AIOA Mock Monitoring API",
    description="Monitoring APIs for the Agentic Integration Operations Assistant",
    version="0.1.0",
)
# register all application health endpoints to main app
app.include_router(application_health_router)

# register all component health endpoints to main app
app.include_router(component_health_router)


# to check if AIOA Monitoring application is up and running
@app.get("/health")
def health_check() -> dict[str, str]:
    return {
        "status": "UP",
        "service": "AIOA Monitoring API",
    }
