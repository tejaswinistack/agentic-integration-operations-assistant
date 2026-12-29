from collections.abc import Iterator
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from aioa.application.commands.create_investigation import CreateInvestigationCommand
from aioa.application.services import investigation_service as service_module
from aioa.application.services.investigation_service import InvestigationService
from aioa.domain.investigation import Investigation, InvestigationStatus
from aioa.persistence.models import Base


@pytest.fixture
def investigation_service(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[InvestigationService]:
    # Use an isolated in-memory SQLite database for every test.
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(bind=engine)

    test_session_factory = sessionmaker(bind=engine)

    # Replace application configuration and database dependencies.
    monkeypatch.setattr(
        service_module,
        "get_session_factory",
        lambda: test_session_factory,
    )
    monkeypatch.setattr(
        service_module,
        "get_settings",
        lambda: SimpleNamespace(max_recovery_attempts=3),
    )

    service = InvestigationService()

    yield service

    engine.dispose()


@pytest.fixture
def created_investigation(
    investigation_service: InvestigationService,
) -> Investigation:
    command = CreateInvestigationCommand(
        error_details="Orders API returning HTTP 504",
        source_application="Order Management",
        reference_id="ORD-TEST-1001",
        api_name="Orders API",
        api_endpoint="/api/orders",
    )

    return investigation_service.create_investigation(command)


def test_create_investigation_persists_updated_incident_context(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
) -> None:
    retrieved = investigation_service.get_investigation(created_investigation.investigation_id)

    assert retrieved is not None
    assert retrieved.incident_context == {
        "description": "Orders API returning HTTP 504",
        "source_application": "Order Management",
        "reference_id": "ORD-TEST-1001",
        "api_name": "Orders API",
        "api_endpoint": "/api/orders",
        "affected_systems": [],
    }


def test_update_investigation_to_in_progress(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
) -> None:
    updated = investigation_service.update_investigation_status(
        investigation_id=created_investigation.investigation_id,
        status=InvestigationStatus.IN_PROGRESS,
    )

    assert updated is not None
    assert updated.status == InvestigationStatus.IN_PROGRESS
    assert updated.started_at is not None
    assert updated.finished_at is None
    assert updated.updated_at > created_investigation.updated_at


def test_in_progress_does_not_overwrite_existing_started_at(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
) -> None:
    first_update = investigation_service.update_investigation_status(
        investigation_id=created_investigation.investigation_id,
        status=InvestigationStatus.IN_PROGRESS,
    )

    assert first_update is not None
    original_started_at = first_update.started_at

    second_update = investigation_service.update_investigation_status(
        investigation_id=created_investigation.investigation_id,
        status=InvestigationStatus.IN_PROGRESS,
    )

    assert second_update is not None
    assert second_update.started_at == original_started_at


def test_update_investigation_to_completed(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
) -> None:
    updated = investigation_service.update_investigation_status(
        investigation_id=created_investigation.investigation_id,
        status=InvestigationStatus.COMPLETED,
    )

    assert updated is not None
    assert updated.status == InvestigationStatus.COMPLETED
    assert updated.finished_at is not None
    assert updated.updated_at > created_investigation.updated_at


def test_update_investigation_to_failed(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
) -> None:
    failure_reason = "Monitoring service unavailable"

    updated = investigation_service.update_investigation_status(
        investigation_id=created_investigation.investigation_id,
        status=InvestigationStatus.FAILED,
        failure_reason=failure_reason,
    )

    assert updated is not None
    assert updated.status == InvestigationStatus.FAILED
    assert updated.finished_at is not None
    assert updated.last_failure_reason == failure_reason


@pytest.mark.parametrize(
    "terminal_status",
    [
        InvestigationStatus.COMPLETED,
        InvestigationStatus.FAILED,
        InvestigationStatus.CANCELLED,
    ],
)
def test_terminal_investigation_cannot_be_updated(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
    terminal_status: InvestigationStatus,
) -> None:
    terminal = investigation_service.update_investigation_status(
        investigation_id=created_investigation.investigation_id,
        status=terminal_status,
    )

    assert terminal is not None
    assert terminal.status == terminal_status
    assert terminal.finished_at is not None

    with pytest.raises(ValueError, match="already in terminal status"):
        investigation_service.update_investigation_status(
            investigation_id=created_investigation.investigation_id,
            status=InvestigationStatus.IN_PROGRESS,
        )

    retrieved = investigation_service.get_investigation(created_investigation.investigation_id)

    assert retrieved is not None
    assert retrieved.status == terminal_status
    assert retrieved.finished_at == terminal.finished_at


def test_update_preserves_unrelated_investigation_fields(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
) -> None:
    updated = investigation_service.update_investigation_status(
        investigation_id=created_investigation.investigation_id,
        status=InvestigationStatus.IN_PROGRESS,
    )

    assert updated is not None
    assert updated.investigation_id == created_investigation.investigation_id
    assert updated.thread_id == created_investigation.thread_id
    assert updated.display_id == created_investigation.display_id
    assert updated.incident_context == created_investigation.incident_context
    assert updated.outcome == created_investigation.outcome
    assert updated.recovery_attempt_count == created_investigation.recovery_attempt_count
    assert updated.max_recovery_attempts == created_investigation.max_recovery_attempts
    assert updated.created_at == created_investigation.created_at


def test_update_nonexistent_investigation_returns_none(
    investigation_service: InvestigationService,
) -> None:
    updated = investigation_service.update_investigation_status(
        investigation_id=uuid4(),
        status=InvestigationStatus.IN_PROGRESS,
    )

    assert updated is None


def test_updated_at_is_persisted_to_database(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
) -> None:
    updated = investigation_service.update_investigation_status(
        investigation_id=created_investigation.investigation_id,
        status=InvestigationStatus.IN_PROGRESS,
    )

    assert updated is not None

    # Retrieve through a new database session.
    retrieved = investigation_service.get_investigation(created_investigation.investigation_id)

    assert retrieved is not None
    assert retrieved.updated_at == updated.updated_at
    assert retrieved.updated_at > created_investigation.updated_at
