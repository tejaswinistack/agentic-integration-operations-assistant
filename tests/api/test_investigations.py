from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pytest import MonkeyPatch

from aioa.api.main import app
from aioa.api.routes import investigations
from aioa.domain.investigation import InvestigationStatus

client = TestClient(app)


def test_successful_investigation_creation(
    monkeypatch: MonkeyPatch,
) -> None:
    # Prepare a simulated persisted investigation.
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

    # Mock the investigation service.
    mock_service = Mock()
    mock_service.create_investigation.return_value = persisted_investigation

    monkeypatch.setattr(
        investigations,
        "InvestigationService",
        lambda: mock_service,
    )

    # Mock the application-scoped execution service.
    mock_execution_service = Mock()

    fastapi_app: FastAPI = app

    monkeypatch.setattr(
        fastapi_app.state,
        "investigation_execution_service",
        mock_execution_service,
        raising=False,
    )

    # Submit an investigation request.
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

    # Verify API acknowledgement.
    assert response.status_code == 201

    response_data = response.json()

    assert response_data["investigation_id"] == str(investigation_id)
    assert response_data["thread_id"] == thread_id
    assert response_data["display_id"] == "AIOA-20261223-001"
    assert response_data["status"] == InvestigationStatus.CREATED.value
    assert response_data["created_at"] == created_at.isoformat().replace("+00:00", "Z")

    # Verify investigation creation.
    mock_service.create_investigation.assert_called_once()

    # Verify background execution was triggered with the correct ID.
    mock_execution_service.execute_investigation.assert_called_once_with(investigation_id)

def test_successful_investigation_status_retrieval(
    monkeypatch: MonkeyPatch,
) -> None:
    investigation_id = uuid4()
    created_at = datetime(2026, 12, 23, 10, 30, tzinfo=UTC)
    started_at = datetime(2026, 12, 23, 10, 31, tzinfo=UTC)
    updated_at = datetime(2026, 12, 23, 10, 32, tzinfo=UTC)

    persisted_investigation = SimpleNamespace(
        investigation_id=investigation_id,
        display_id="AIOA-20261223-001",
        status=InvestigationStatus.IN_PROGRESS,
        created_at=created_at,
        started_at=started_at,
        finished_at=None,
        updated_at=updated_at,
        last_failure_reason=None,
    )

    mock_service = Mock()
    mock_service.get_investigation.return_value = persisted_investigation

    monkeypatch.setattr(
        investigations,
        "InvestigationService",
        lambda: mock_service,
    )

    response = client.get(
        f"/api/v1/investigations/{investigation_id}/status"
    )

    assert response.status_code == 200

    response_data = response.json()

    assert response_data["investigation_id"] == str(investigation_id)
    assert response_data["display_id"] == "AIOA-20261223-001"
    assert response_data["status"] == InvestigationStatus.IN_PROGRESS.value
    assert response_data["created_at"] == created_at.isoformat().replace("+00:00", "Z")
    assert response_data["started_at"] == started_at.isoformat().replace("+00:00", "Z")
    assert response_data["finished_at"] is None
    assert response_data["updated_at"] == updated_at.isoformat().replace("+00:00", "Z")
    assert response_data["last_failure_reason"] is None

    mock_service.get_investigation.assert_called_once_with(
        investigation_id=investigation_id,
    )

def test_investigation_status_not_found(
    monkeypatch: MonkeyPatch,
) -> None:
    investigation_id = uuid4()

    mock_service = Mock()
    mock_service.get_investigation.return_value = None

    monkeypatch.setattr(
        investigations,
        "InvestigationService",
        lambda: mock_service,
    )

    response = client.get(
        f"/api/v1/investigations/{investigation_id}/status"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        f"Investigation not found: {investigation_id}"
    )

    mock_service.get_investigation.assert_called_once_with(
        investigation_id=investigation_id,
    )