# provides database operations for investigation domain entities

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from aioa.domain.investigation import Investigation as InvestigationEntity
from aioa.domain.investigation import InvestigationStatus
from aioa.persistence.models.investigation import Investigation as InvestigationORM


class InvestigationRepository:
    """Handles persistence operations for investigations."""

    def __init__(self, session: Session) -> None:
        self._session = session

    # creates and persists a new investigation
    def create(self, investigation: InvestigationEntity) -> InvestigationEntity:
        investigation_orm = InvestigationORM(
            investigation_id=investigation.investigation_id,
            thread_id=investigation.thread_id,
            display_id=investigation.display_id,
            status=investigation.status,
            outcome=investigation.outcome,
            final_findings=investigation.final_findings,
            created_at=investigation.created_at,
            started_at=investigation.started_at,
            finished_at=investigation.finished_at,
            recovery_attempt_count=investigation.recovery_attempt_count,
            max_recovery_attempts=investigation.max_recovery_attempts,
            last_failure_reason=investigation.last_failure_reason,
            last_recovery_at=investigation.last_recovery_at,
            incident_context=investigation.incident_context,
            updated_at=investigation.updated_at,
        )

        self._session.add(investigation_orm)
        self._session.flush()

        return self._to_domain(investigation_orm)

    def update(self, investigation: InvestigationEntity) -> InvestigationEntity | None:
        investigation_orm = self._session.get(InvestigationORM, investigation.investigation_id)

        if investigation_orm is None:
            return None

        investigation_orm.status = investigation.status
        investigation_orm.outcome = investigation.outcome
        investigation_orm.final_findings = investigation.final_findings
        investigation_orm.started_at = investigation.started_at
        investigation_orm.finished_at = investigation.finished_at
        investigation_orm.updated_at = investigation.updated_at
        investigation_orm.recovery_attempt_count = investigation.recovery_attempt_count
        investigation_orm.last_failure_reason = investigation.last_failure_reason
        investigation_orm.last_recovery_at = investigation.last_recovery_at

        self._session.flush()

        return self._to_domain(investigation_orm)

    # retrieves an investigation using its business identifier
    def get_by_id(self, investigation_id: UUID) -> InvestigationEntity | None:
        investigation_orm = self._session.get(
            InvestigationORM,
            investigation_id,
        )

        if investigation_orm is None:
            return None

        return self._to_domain(investigation_orm)

    # retrieves an investigation using its LangGraph thread identifier
    def get_by_thread_id(self, thread_id: str) -> InvestigationEntity | None:
        statement = select(InvestigationORM).where(InvestigationORM.thread_id == thread_id)

        investigation_orm = self._session.scalar(statement)

        if investigation_orm is None:
            return None

        return self._to_domain(investigation_orm)

    # retrieves investigations, ordered by most recently created
    def list_paginated(
        self,
        page: int,
        page_size: int,
    ) -> tuple[list[InvestigationEntity], int]:

        offset = (page - 1) * page_size

        # retrieve total investigation count
        count_statement = select(func.count()).select_from(InvestigationORM)
        total_count = self._session.scalar(count_statement) or 0

        # retrieve requested page
        statement = (
            select(InvestigationORM)
            .order_by(
                InvestigationORM.created_at.desc(),
                InvestigationORM.investigation_id.desc(),
            )
            .offset(offset)
            .limit(page_size)
        )

        investigations = self._session.scalars(statement).all()

        return (
            [self._to_domain(item) for item in investigations],
            total_count,
        )

    def list_recovery_candidates(self) -> list[InvestigationEntity]:
        """Retrieve investigations eligible for startup recovery."""

        statement = (
            select(InvestigationORM)
            .where(
                InvestigationORM.status.in_(
                    [
                        InvestigationStatus.CREATED,
                        InvestigationStatus.IN_PROGRESS,
                    ]
                ),
                InvestigationORM.recovery_attempt_count < InvestigationORM.max_recovery_attempts,
            )
            .order_by(
                InvestigationORM.created_at.asc(),
                InvestigationORM.investigation_id.asc(),
            )
        )

        investigations = self._session.scalars(statement).all()

        return [self._to_domain(item) for item in investigations]

    # converts an ORM investigation into its domain representation
    @staticmethod
    def _to_domain(investigation_orm: InvestigationORM) -> InvestigationEntity:
        return InvestigationEntity(
            investigation_id=investigation_orm.investigation_id,
            thread_id=investigation_orm.thread_id,
            display_id=investigation_orm.display_id,
            status=investigation_orm.status,
            outcome=investigation_orm.outcome,
            final_findings=investigation_orm.final_findings,
            created_at=InvestigationRepository._normalize_required_timestamp(
                investigation_orm.created_at
            ),
            started_at=InvestigationRepository._normalize_timestamp(investigation_orm.started_at),
            finished_at=InvestigationRepository._normalize_timestamp(investigation_orm.finished_at),
            recovery_attempt_count=investigation_orm.recovery_attempt_count,
            max_recovery_attempts=investigation_orm.max_recovery_attempts,
            last_failure_reason=investigation_orm.last_failure_reason,
            last_recovery_at=InvestigationRepository._normalize_timestamp(
                investigation_orm.last_recovery_at
            ),
            incident_context=investigation_orm.incident_context,
            updated_at=InvestigationRepository._normalize_required_timestamp(
                investigation_orm.updated_at
            ),
        )

    # normalizes database timestamps to timezone-aware UTC values for required timestamps
    @staticmethod
    def _normalize_required_timestamp(value: datetime | None) -> datetime:
        if value is None:
            raise ValueError("Required timestamp is missing.")

        if value.tzinfo is None or value.utcoffset() is None:
            return value.replace(tzinfo=UTC)

        return value.astimezone(UTC)

    # normalizes database timestamps to timezone-aware UTC values for optional timestamps
    @staticmethod
    def _normalize_timestamp(value: datetime | None) -> datetime | None:
        if value is None:
            return None

        # SQLite may return naive timestamps even when timezone=True is configured.
        # AIOA writes these timestamps in UTC, so restore the UTC timezone.
        if value.tzinfo is None or value.utcoffset() is None:
            return value.replace(tzinfo=UTC)

        return value.astimezone(UTC)
