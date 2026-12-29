from collections.abc import Iterator
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, configure_mappers

from aioa.persistence.models.base import Base
from aioa.persistence.models.evidence import EvidenceRecord
from aioa.persistence.models.hypothesis import Hypothesis
from aioa.persistence.models.investigation import Investigation
from aioa.persistence.models.tool_execution import ToolExecution


@pytest.fixture
def session() -> Iterator[Session]:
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
            "description": "Payment API returning HTTP 503",
            "source_application": "PaymentService",
            "reference_id": None,
            "api_name": "PaymentAPI",
            "api_endpoint": None,
            "affected_systems": [],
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
            "description": "Payment API returning HTTP 503",
            "source_application": "PaymentService",
            "reference_id": None,
            "api_name": "PaymentAPI",
            "api_endpoint": None,
            "affected_systems": [],
        },
    )

    session.add(investigation)

    with pytest.raises(IntegrityError):
        session.flush()


def test_persists_updated_incident_context(session: Session) -> None:
    incident_context = {
        "description": "Payment API returning HTTP 503",
        "source_application": "PaymentService",
        "reference_id": "PAY-109",
        "api_name": "PaymentAPI",
        "api_endpoint": "/api/payments",
        "affected_systems": ["API Gateway"],
    }

    investigation = Investigation(
        thread_id=str(uuid4()),
        display_id="INV-TEST-002",
        recovery_attempt_count=0,
        max_recovery_attempts=3,
        incident_context=incident_context,
    )

    session.add(investigation)
    session.flush()

    persisted = session.get(Investigation, investigation.investigation_id)

    assert persisted is not None
    assert persisted.incident_context == incident_context


def test_model_relationships_are_configured() -> None:
    configure_mappers()

    investigation_relationships = inspect(Investigation).relationships
    evidence_relationships = inspect(EvidenceRecord).relationships
    tool_execution_relationships = inspect(ToolExecution).relationships
    hypothesis_relationships = inspect(Hypothesis).relationships

    # Investigation relationships
    assert investigation_relationships["evidence_records"].mapper.class_ is EvidenceRecord
    assert investigation_relationships["tool_executions"].mapper.class_ is ToolExecution
    assert investigation_relationships["hypotheses"].mapper.class_ is Hypothesis

    # EvidenceRecord relationships
    assert evidence_relationships["investigation"].mapper.class_ is Investigation
    assert evidence_relationships["tool_execution"].mapper.class_ is ToolExecution

    # ToolExecution relationships
    assert tool_execution_relationships["investigation"].mapper.class_ is Investigation
    assert tool_execution_relationships["evidence_records"].mapper.class_ is EvidenceRecord

    # Hypothesis relationship
    assert hypothesis_relationships["investigation"].mapper.class_ is Investigation

    # Verify bidirectional relationship configuration
    assert investigation_relationships["evidence_records"].back_populates == "investigation"
    assert investigation_relationships["tool_executions"].back_populates == "investigation"
    assert hypothesis_relationships["investigation"].back_populates == "hypotheses"
