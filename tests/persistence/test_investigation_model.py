from uuid import uuid4

import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, configure_mappers

from aioa.persistence.models.base import Base
from aioa.persistence.models.evidence import EvidenceRecord
from aioa.persistence.models.investigation import Investigation
from aioa.persistence.models.tool_execution import ToolExecution


@pytest.fixture
def session():
    engine = create_engine("sqlite:///:memory:")

    Base.metadata.create_all(engine)

    with Session(engine) as db_session:
        yield db_session

    engine.dispose()


def test_rejects_negative_recovery_attempt_count(session: Session) -> None:
    investigation = Investigation(
        thread_id=str(uuid4()),
        display_id="INV-TEST-001",
        recovery_attempt_count=-1,
        max_recovery_attempts=3,
        incident_context={
            "title": None,
            "description": "Payment API returning HTTP 503",
            "source_application": "PaymentService",
            "reference_id": None,
            "api_name": "PaymentAPI",
            "api_endpoint": None,
            "environment": None,
            "affected_systems": [],
            "correlation_ids": [],
            "time_window_start": None,
            "time_window_end": None,
        },
    )

    session.add(investigation)

    with pytest.raises(IntegrityError):
        session.flush()


@pytest.mark.parametrize(
    ("recovery_attempt_count", "max_recovery_attempts"),
    [
        (-1, 3),  # Negative recovery count
        (0, -1),  # Negative maximum
        (4, 3),  # Recovery count exceeds maximum
    ],
)
def test_rejects_invalid_recovery_counts(
    session: Session,
    recovery_attempt_count: int,
    max_recovery_attempts: int,
) -> None:
    investigation = Investigation(
        thread_id=str(uuid4()),
        display_id="INV-TEST-001",
        recovery_attempt_count=recovery_attempt_count,
        max_recovery_attempts=max_recovery_attempts,
        incident_context={
            "title": None,
            "description": "Payment API returning HTTP 503",
            "source_application": "PaymentService",
            "reference_id": None,
            "api_name": "PaymentAPI",
            "api_endpoint": None,
            "environment": None,
            "affected_systems": [],
            "correlation_ids": [],
            "time_window_start": None,
            "time_window_end": None,
        },
    )

    session.add(investigation)

    with pytest.raises(IntegrityError):
        session.flush()


def test_model_relationships_are_configured() -> None:
    configure_mappers()

    assert inspect(Investigation).relationships["evidence_records"].mapper.class_ is EvidenceRecord
    assert inspect(Investigation).relationships["tool_executions"].mapper.class_ is ToolExecution

    assert inspect(EvidenceRecord).relationships["investigation"].mapper.class_ is Investigation
    assert inspect(EvidenceRecord).relationships["tool_execution"].mapper.class_ is ToolExecution

    assert inspect(ToolExecution).relationships["investigation"].mapper.class_ is Investigation
    assert inspect(ToolExecution).relationships["evidence_records"].mapper.class_ is EvidenceRecord
