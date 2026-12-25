from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from aioa.domain.evidence import EvidenceRecord as EvidenceEntity
from aioa.persistence.models.evidence import EvidenceRecord as EvidenceORM


class EvidenceRepository:
    """Handles persistence operations for evidence records."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, evidence: EvidenceEntity) -> EvidenceEntity:
        evidence_orm = EvidenceORM(
            evidence_id=evidence.evidence_id,
            investigation_id=evidence.investigation_id,
            tool_execution_id=evidence.tool_execution_id,
            source=evidence.source,
            payload=evidence.payload,
            observed_at=evidence.observed_at,
            collected_at=evidence.collected_at,
        )

        self._session.add(evidence_orm)
        self._session.flush()

        return self._to_domain(evidence_orm)

    def get_by_id(self, evidence_id: UUID) -> EvidenceEntity | None:
        evidence_orm = self._session.get(EvidenceORM, evidence_id)

        if evidence_orm is None:
            return None

        return self._to_domain(evidence_orm)

    def list_by_investigation_id(self, investigation_id: UUID) -> list[EvidenceEntity]:
        statement = (
            select(EvidenceORM)
            .where(EvidenceORM.investigation_id == investigation_id)
            .order_by(
                EvidenceORM.collected_at,
                EvidenceORM.evidence_id,
            )
        )

        evidence_records = self._session.scalars(statement).all()

        return [self._to_domain(record) for record in evidence_records]

    def list_by_tool_execution_id(self, tool_execution_id: UUID) -> list[EvidenceEntity]:
        statement = (
            select(EvidenceORM)
            .where(EvidenceORM.tool_execution_id == tool_execution_id)
            .order_by(
                EvidenceORM.collected_at,
                EvidenceORM.evidence_id,
            )
        )

        evidence_records = self._session.scalars(statement).all()

        return [self._to_domain(record) for record in evidence_records]

    @staticmethod
    def _to_domain(evidence_orm: EvidenceORM) -> EvidenceEntity:
        return EvidenceEntity(
            evidence_id=evidence_orm.evidence_id,
            investigation_id=evidence_orm.investigation_id,
            tool_execution_id=evidence_orm.tool_execution_id,
            source=evidence_orm.source,
            payload=evidence_orm.payload,
            observed_at=EvidenceRepository._normalize_timestamp(evidence_orm.observed_at),
            collected_at=EvidenceRepository._normalize_required_timestamp(
                evidence_orm.collected_at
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

    @staticmethod
    def _normalize_timestamp(value: datetime | None) -> datetime | None:
        if value is None:
            return None

        if value.tzinfo is None or value.utcoffset() is None:
            return value.replace(tzinfo=UTC)

        return value.astimezone(UTC)
