from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from aioa.domain.investigation import InvestigationStatus
from aioa.persistence.models.base import Base
from aioa.persistence.models.investigation import Investigation as InvestigationORM
from aioa.persistence.repositories.investigation_repository import InvestigationRepository


@pytest.fixture
def session() -> Iterator[Session]:
    engine = create_engine("sqlite:///:memory:")

    Base.metadata.create_all(engine)

    with Session(engine) as db_session:
        yield db_session

    engine.dispose()


def create_investigation(
    *,
    status: InvestigationStatus,
    created_at: datetime,
    recovery_attempt_count: int = 0,
    max_recovery_attempts: int = 3,
    investigation_id: UUID | None = None,
) -> InvestigationORM:
    return InvestigationORM(
        investigation_id=investigation_id or uuid4(),
        thread_id=str(uuid4()),
        display_id=f"INV-{uuid4().hex[:12]}",
        status=status,
        created_at=created_at,
        updated_at=created_at,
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


def test_returns_created_and_in_progress_investigations_with_remaining_attempts(
    session: Session,
) -> None:
    current_time = datetime.now(UTC)

    created_investigation = create_investigation(
        status=InvestigationStatus.CREATED,
        created_at=current_time,
    )

    in_progress_investigation = create_investigation(
        status=InvestigationStatus.IN_PROGRESS,
        created_at=current_time + timedelta(minutes=1),
        recovery_attempt_count=1,
        max_recovery_attempts=3,
    )

    session.add_all([created_investigation, in_progress_investigation])
    session.flush()

    repository = InvestigationRepository(session)

    candidates = repository.list_recovery_candidates()

    candidate_ids = {item.investigation_id for item in candidates}

    assert candidate_ids == {
        created_investigation.investigation_id,
        in_progress_investigation.investigation_id,
    }


@pytest.mark.parametrize(
    "status",
    [
        InvestigationStatus.PAUSED,
        InvestigationStatus.WAITING_FOR_APPROVAL,
        InvestigationStatus.COMPLETED,
        InvestigationStatus.FAILED,
        InvestigationStatus.CANCELLED,
    ],
)
def test_excludes_investigations_with_non_recoverable_statuses(
    session: Session,
    status: InvestigationStatus,
) -> None:
    investigation = create_investigation(
        status=status,
        created_at=datetime.now(UTC),
    )

    session.add(investigation)
    session.flush()

    repository = InvestigationRepository(session)

    candidates = repository.list_recovery_candidates()

    assert candidates == []


def test_excludes_investigations_with_exhausted_recovery_attempts(
    session: Session,
) -> None:
    current_time = datetime.now(UTC)

    eligible_investigation = create_investigation(
        status=InvestigationStatus.IN_PROGRESS,
        created_at=current_time,
        recovery_attempt_count=1,
        max_recovery_attempts=3,
    )

    exhausted_investigation = create_investigation(
        status=InvestigationStatus.IN_PROGRESS,
        created_at=current_time + timedelta(minutes=1),
        recovery_attempt_count=3,
        max_recovery_attempts=3,
    )

    session.add_all([eligible_investigation, exhausted_investigation])
    session.flush()

    repository = InvestigationRepository(session)

    candidates = repository.list_recovery_candidates()

    assert [item.investigation_id for item in candidates] == [
        eligible_investigation.investigation_id
    ]


def test_returns_recovery_candidates_in_oldest_first_order(
    session: Session,
) -> None:
    current_time = datetime.now(UTC)

    newer_investigation = create_investigation(
        status=InvestigationStatus.CREATED,
        created_at=current_time + timedelta(minutes=2),
    )

    oldest_investigation = create_investigation(
        status=InvestigationStatus.CREATED,
        created_at=current_time,
    )

    middle_investigation = create_investigation(
        status=InvestigationStatus.IN_PROGRESS,
        created_at=current_time + timedelta(minutes=1),
    )

    session.add_all(
        [
            newer_investigation,
            oldest_investigation,
            middle_investigation,
        ]
    )
    session.flush()

    repository = InvestigationRepository(session)

    candidates = repository.list_recovery_candidates()

    assert [item.investigation_id for item in candidates] == [
        oldest_investigation.investigation_id,
        middle_investigation.investigation_id,
        newer_investigation.investigation_id,
    ]


def test_uses_investigation_id_as_tiebreaker_for_same_creation_timestamp(
    session: Session,
) -> None:
    current_time = datetime.now(UTC)

    first_id = UUID("00000000-0000-0000-0000-000000000001")
    second_id = UUID("00000000-0000-0000-0000-000000000002")

    second_investigation = create_investigation(
        status=InvestigationStatus.CREATED,
        created_at=current_time,
        investigation_id=second_id,
    )

    first_investigation = create_investigation(
        status=InvestigationStatus.IN_PROGRESS,
        created_at=current_time,
        investigation_id=first_id,
    )

    session.add_all([second_investigation, first_investigation])
    session.flush()

    repository = InvestigationRepository(session)

    candidates = repository.list_recovery_candidates()

    assert [item.investigation_id for item in candidates] == [
        first_id,
        second_id,
    ]


def test_returns_empty_list_when_no_recovery_candidates_exist(
    session: Session,
) -> None:
    repository = InvestigationRepository(session)

    candidates = repository.list_recovery_candidates()

    assert candidates == []
