from datetime import UTC, datetime

import pytest
from mock_services.integration_ops_monitoring_api.schemas.application_health import (
    ApplicationHealthResponse,
    HealthCheckResult,
)
from pydantic import ValidationError


# test 1 : validate integration server health
def test_valid_application_health_response() -> None:
    response = ApplicationHealthResponse(
        application_id="is-int-01",
        application_name="Integration Server 01",
        application_type="INTEGRATION_SERVER",
        environment="production",
        status="UP",
        checks={
            "process": HealthCheckResult(
                status="UP",
                message="Server process is running",
            ),
            "https_listener": HealthCheckResult(
                status="UP",
                message="HTTPS listener is available",
            ),
        },
        observed_at=datetime.now(UTC),
    )

    assert response.application_id == "is-int-01"
    assert response.status == "UP"
    assert isinstance(response.checks["process"], HealthCheckResult)


# test 2 | reject unsupported application type and status
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("status", "HEALTHY"),
        ("application_type", "DATABASE"),
    ],
)
def test_rejects_invalid_values(field: str, value: str) -> None:
    data = {
        "application_id": "oms",
        "application_name": "Order Management System",
        "application_type": "BACKEND_APPLICATION",
        "environment": "production",
        "status": "UP",
        "checks": {
            "health_endpoint": {"status": "UP"},
        },
        "observed_at": datetime.now(UTC),
    }

    data[field] = value

    with pytest.raises(ValidationError):
        ApplicationHealthResponse.model_validate(data)


# test 3 | reject incomplete health status response
def test_rejects_missing_required_field() -> None:
    data = {
        "application_name": "Integration Server 01",
        "application_type": "INTEGRATION_SERVER",
        "environment": "production",
        "status": "UP",
        "checks": {
            "process": {"status": "UP"},
        },
        "observed_at": datetime.now(UTC),
    }

    with pytest.raises(ValidationError):
        ApplicationHealthResponse.model_validate(data)
