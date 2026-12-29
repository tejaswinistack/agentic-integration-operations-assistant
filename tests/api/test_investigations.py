from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pytest import MonkeyPatch

from aioa.api.main import app
from aioa.api.routes import investigations
from aioa.domain.evidence import EvidenceRecord
from aioa.domain.hypothesis import (
    Hypothesis,
    HypothesisAssessment,
    HypothesisConfidence,
    HypothesisEvidenceLink,
    HypothesisEvidenceRole,
    HypothesisStatus,
)
from aioa.domain.investigation import InvestigationOutcome, InvestigationStatus

client = TestClient(app)


def test_successful_investigation_creation(
    monkeypatch: MonkeyPatch,
) -> None:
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

    mock_service = Mock()
    mock_service.create_investigation.return_value = persisted_investigation

    monkeypatch.setattr(
        investigations,
        "InvestigationService",
        lambda: mock_service,
    )

    mock_execution_service = Mock()

    fastapi_app: FastAPI = app

    monkeypatch.setattr(
        fastapi_app.state,
        "investigation_execution_service",
        mock_execution_service,
        raising=False,
    )

    request_payload = {
        "error_details": "Orders API intermittently returning HTTP 504 errors",
        "source_application": "Orders API",
        "api_name": "CreateOrder",
        "api_endpoint": "/api/orders",
        "reference_id": "ORD-TEST-1001",
    }

    response = client.post(
        "/api/v1/investigations",
        json=request_payload,
    )

    assert response.status_code == 201

    response_data = response.json()

    assert response_data["investigation_id"] == str(investigation_id)
    assert response_data["thread_id"] == thread_id
    assert response_data["display_id"] == "AIOA-20261223-001"
    assert response_data["status"] == InvestigationStatus.CREATED.value
    assert response_data["created_at"] == created_at.isoformat().replace("+00:00", "Z")

    mock_service.create_investigation.assert_called_once()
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

    response = client.get(f"/api/v1/investigations/{investigation_id}/status")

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

    response = client.get(f"/api/v1/investigations/{investigation_id}/status")

    assert response.status_code == 404
    assert response.json()["detail"] == f"Investigation not found: {investigation_id}"

    mock_service.get_investigation.assert_called_once_with(
        investigation_id=investigation_id,
    )


def test_investigation_results_without_findings(
    monkeypatch: MonkeyPatch,
) -> None:
    investigation_id = uuid4()
    created_at = datetime(2026, 12, 23, 10, 30, tzinfo=UTC)

    investigation = SimpleNamespace(
        investigation_id=investigation_id,
        display_id="AIOA-20261223-001",
        incident_context={
            "description": "Orders API intermittently returning HTTP 504 errors",
            "source_application": "Orders API",
            "reference_id": None,
            "api_name": "CreateOrder",
            "api_endpoint": "/api/orders",
            "affected_systems": [],
        },
        status=InvestigationStatus.IN_PROGRESS,
        outcome=None,
        final_findings=None,
        created_at=created_at,
        started_at=created_at,
        finished_at=None,
        updated_at=created_at,
    )

    mock_service = Mock()
    mock_service.get_investigation_results.return_value = (
        investigation,
        [],
        [],
        [],
    )

    monkeypatch.setattr(
        investigations,
        "InvestigationService",
        lambda: mock_service,
    )

    response = client.get(f"/api/v1/investigations/{investigation_id}/results")

    assert response.status_code == 200

    response_data = response.json()

    assert response_data["investigation"]["investigation_id"] == str(investigation_id)
    assert response_data["investigation"]["reference_id"] is None
    assert response_data["investigation"]["status"] == InvestigationStatus.IN_PROGRESS.value
    assert response_data["investigation"]["outcome"] is None
    assert response_data["investigation"]["final_findings"] is None

    assert response_data["hypotheses"] == []
    assert response_data["evidence"] == []
    assert response_data["hypothesis_evidence_links"] == []

    mock_service.get_investigation_results.assert_called_once_with(
        investigation_id=investigation_id,
    )


def test_investigation_results_not_found(
    monkeypatch: MonkeyPatch,
) -> None:
    investigation_id = uuid4()

    mock_service = Mock()
    mock_service.get_investigation_results.return_value = None

    monkeypatch.setattr(
        investigations,
        "InvestigationService",
        lambda: mock_service,
    )

    response = client.get(f"/api/v1/investigations/{investigation_id}/results")

    assert response.status_code == 404
    assert response.json()["detail"] == f"Investigation not found: {investigation_id}"

    mock_service.get_investigation_results.assert_called_once_with(
        investigation_id=investigation_id,
    )


def test_successful_investigation_results_retrieval(
    monkeypatch: MonkeyPatch,
) -> None:
    investigation_id = uuid4()
    hypothesis_id = uuid4()
    evidence_id = uuid4()
    tool_execution_id = uuid4()

    created_at = datetime(2026, 12, 23, 10, 30, tzinfo=UTC)
    updated_at = datetime(2026, 12, 23, 10, 35, tzinfo=UTC)

    final_findings = "Backend service response latency caused the API timeout."

    investigation = SimpleNamespace(
        investigation_id=investigation_id,
        display_id="AIOA-20261223-001",
        incident_context={
            "description": "Orders API intermittently returning HTTP 504 errors",
            "source_application": "Orders API",
            "reference_id": "ORD-TEST-1001",
            "api_name": "CreateOrder",
            "api_endpoint": "/api/orders",
            "affected_systems": [],
        },
        status=InvestigationStatus.COMPLETED,
        outcome=InvestigationOutcome.ROOT_CAUSE_IDENTIFIED,
        final_findings=final_findings,
        created_at=created_at,
        started_at=created_at,
        finished_at=updated_at,
        updated_at=updated_at,
    )

    hypothesis = Hypothesis(
        hypothesis_id=hypothesis_id,
        investigation_id=investigation_id,
        description="Backend service response latency caused the API timeout",
        rationale="The monitoring data indicates elevated backend latency",
        status=HypothesisStatus.CLOSED,
        assessment=HypothesisAssessment.SUPPORTED,
        confidence=HypothesisConfidence.HIGH,
        created_at=created_at,
        updated_at=updated_at,
    )

    evidence = EvidenceRecord(
        evidence_id=evidence_id,
        investigation_id=investigation_id,
        tool_execution_id=tool_execution_id,
        source="monitoring",
        payload={"response_time_ms": 12000},
        observed_at=created_at,
        collected_at=updated_at,
    )

    evidence_link = HypothesisEvidenceLink(
        hypothesis_id=hypothesis_id,
        evidence_id=evidence_id,
        role=HypothesisEvidenceRole.SUPPORTING,
        rationale="Observed response latency exceeds the configured threshold",
    )

    mock_service = Mock()
    mock_service.get_investigation_results.return_value = (
        investigation,
        [hypothesis],
        [evidence],
        [evidence_link],
    )

    monkeypatch.setattr(
        investigations,
        "InvestigationService",
        lambda: mock_service,
    )

    response = client.get(f"/api/v1/investigations/{investigation_id}/results")

    assert response.status_code == 200

    response_data = response.json()

    # Investigation details
    investigation_data = response_data["investigation"]

    assert investigation_data["investigation_id"] == str(investigation_id)
    assert investigation_data["reference_id"] == "ORD-TEST-1001"
    assert investigation_data["status"] == InvestigationStatus.COMPLETED.value
    assert investigation_data["outcome"] == InvestigationOutcome.ROOT_CAUSE_IDENTIFIED.value
    assert investigation_data["final_findings"] == final_findings

    # Hypothesis
    assert len(response_data["hypotheses"]) == 1

    hypothesis_data = response_data["hypotheses"][0]

    assert hypothesis_data["hypothesis_id"] == str(hypothesis_id)
    assert hypothesis_data["description"] == hypothesis.description
    assert hypothesis_data["assessment"] == HypothesisAssessment.SUPPORTED.value
    assert hypothesis_data["confidence"] == HypothesisConfidence.HIGH.value

    # Evidence
    assert len(response_data["evidence"]) == 1

    evidence_data = response_data["evidence"][0]

    assert evidence_data["evidence_id"] == str(evidence_id)
    assert evidence_data["source"] == "monitoring"
    assert evidence_data["payload"] == {"response_time_ms": 12000}

    # Internal execution identifier must not be exposed.
    assert "tool_execution_id" not in evidence_data

    # Hypothesis-evidence association
    assert len(response_data["hypothesis_evidence_links"]) == 1

    link_data = response_data["hypothesis_evidence_links"][0]

    assert link_data["hypothesis_id"] == str(hypothesis_id)
    assert link_data["evidence_id"] == str(evidence_id)
    assert link_data["role"] == HypothesisEvidenceRole.SUPPORTING.value
    assert link_data["rationale"] == evidence_link.rationale

    mock_service.get_investigation_results.assert_called_once_with(
        investigation_id=investigation_id,
    )


def test_successful_investigation_history_includes_reference_id(
    monkeypatch: MonkeyPatch,
) -> None:
    investigation_id = uuid4()
    created_at = datetime(2026, 12, 23, 10, 30, tzinfo=UTC)
    updated_at = datetime(2026, 12, 23, 10, 35, tzinfo=UTC)

    investigation = SimpleNamespace(
        investigation_id=investigation_id,
        display_id="AIOA-20261223-001",
        incident_context={
            "description": "Orders API returning HTTP 504",
            "source_application": "Orders API",
            "reference_id": "ORD-TEST-1001",
            "api_name": "CreateOrder",
            "api_endpoint": "/api/orders",
            "affected_systems": [],
        },
        status=InvestigationStatus.COMPLETED,
        outcome=InvestigationOutcome.ROOT_CAUSE_IDENTIFIED,
        created_at=created_at,
        updated_at=updated_at,
        finished_at=updated_at,
    )

    mock_service = Mock()
    mock_service.list_investigations.return_value = ([investigation], 1)

    monkeypatch.setattr(
        investigations,
        "InvestigationService",
        lambda: mock_service,
    )

    response = client.get("/api/v1/investigations?page=1&page_size=20")

    assert response.status_code == 200

    response_data = response.json()

    assert response_data["total"] == 1
    assert response_data["items"][0]["reference_id"] == "ORD-TEST-1001"

    mock_service.list_investigations.assert_called_once_with(
        page=1,
        page_size=20,
    )
