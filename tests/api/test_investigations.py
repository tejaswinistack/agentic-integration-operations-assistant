from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from aioa.api.main import app
from aioa.api.routes import investigations
from aioa.application.commands.create_investigation import CreateInvestigationCommand
from aioa.domain.investigation import InvestigationStatus

client = TestClient(app)


def test_successful_investigation_creation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:

    # 1. Prepare a simulated persisted investigation

    investigation_id = uuid4()
    thread_id = str(uuid4())
    created_at = datetime(2026, 12, 23, 10, 30, tzinfo=UTC)

    persisted_investigation = SimpleNamespace(
        investigation_id=investigation_id,
        thread_id=thread_id,
        display_id="AIOA-20261223-001",
        status=InvestigationStatus.CREATED,
        created_at=created_at,
    )

    # 2. Prepare a mocked investigation service

    mock_service = Mock()
    mock_service.create_investigation.return_value = persisted_investigation

    monkeypatch.setattr(
        investigations,
        "InvestigationService",
        lambda: mock_service,
    )

    # 3. Submit an investigation request

    request_payload = {
        "error_details": "Orders API intermittently returning HTTP 504 errors",
        "source_application": "Orders API",
        "api_name": "CreateOrder",
        "api_endpoint": "/api/orders",
    }

    response = client.post(
        "/api/v1/investigations",
        json=request_payload,
    )

    # 4. Validate HTTP response

    assert response.status_code == 201

    response_data = response.json()

    assert response_data["investigation_id"] == str(investigation_id)
    assert response_data["thread_id"] == thread_id
    assert response_data["display_id"] == "AIOA-20261223-001"
    assert response_data["status"] == InvestigationStatus.CREATED.value

    assert datetime.fromisoformat(response_data["created_at"].replace("Z", "+00:00")) == created_at

    # 5. Verify service invocation

    mock_service.create_investigation.assert_called_once()

    service_request = mock_service.create_investigation.call_args.args[0]

    assert isinstance(service_request, CreateInvestigationCommand)
    assert service_request.error_details == request_payload["error_details"]
    assert service_request.source_application == request_payload["source_application"]
    assert service_request.api_name == request_payload["api_name"]
    assert service_request.api_endpoint == request_payload["api_endpoint"]


@pytest.mark.parametrize(
    "request_payload",
    [
        {},
        {"error_details": ""},
        {"error_details": "   "},
        {
            "error_details": "Orders API failure",
            "severity": "HIGH",
        },
    ],
    ids=[
        "missing-error-details",
        "empty-error-details",
        "whitespace-error-details",
        "unexpected-field",
    ],
)
def test_invalid_investigation_request_returns_422(
    request_payload: dict,
    monkeypatch: pytest.MonkeyPatch,
) -> None:

    # 1. Prepare a mocked investigation service

    mock_service = Mock()

    monkeypatch.setattr(
        investigations,
        "InvestigationService",
        lambda: mock_service,
    )

    # 2. Submit an invalid investigation request

    response = client.post(
        "/api/v1/investigations",
        json=request_payload,
    )

    # 3. Validate HTTP response

    assert response.status_code == 422

    # 4. Verify service was not invoked

    mock_service.create_investigation.assert_not_called()
