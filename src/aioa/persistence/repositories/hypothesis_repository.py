from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import insert, select, update
from sqlalchemy.orm import Session

from aioa.domain.hypothesis import Hypothesis as HypothesisEntity
from aioa.domain.hypothesis import HypothesisEvidenceLink
from aioa.persistence.models.hypothesis import Hypothesis as HypothesisORM
from aioa.persistence.models.hypothesis_evidence import hypothesis_evidence


class HypothesisRepository:
    """Handles persistence operations for hypotheses."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, hypothesis: HypothesisEntity) -> HypothesisEntity:
        hypothesis_orm = HypothesisORM(
            hypothesis_id=hypothesis.hypothesis_id,
            investigation_id=hypothesis.investigation_id,
            description=hypothesis.description,
            rationale=hypothesis.rationale,
            status=hypothesis.status,
            assessment=hypothesis.assessment,
            confidence=hypothesis.confidence,
            created_at=hypothesis.created_at,
            updated_at=hypothesis.updated_at,
        )

        self._session.add(hypothesis_orm)
        self._session.flush()

        return self._to_domain(hypothesis_orm)

    def get_by_id(self, hypothesis_id: UUID) -> HypothesisEntity | None:
        hypothesis_orm = self._session.get(HypothesisORM, hypothesis_id)

        if hypothesis_orm is None:
            return None

        return self._to_domain(hypothesis_orm)

    def list_by_investigation_id(self, investigation_id: UUID) -> list[HypothesisEntity]:
        statement = (
            select(HypothesisORM)
            .where(HypothesisORM.investigation_id == investigation_id)
            .order_by(
                HypothesisORM.created_at,
                HypothesisORM.hypothesis_id,
            )
        )

        hypotheses = self._session.scalars(statement).all()

        return [self._to_domain(hypothesis) for hypothesis in hypotheses]

    def update(self, hypothesis: HypothesisEntity) -> HypothesisEntity | None:
        hypothesis_orm = self._session.get(HypothesisORM, hypothesis.hypothesis_id)

        if hypothesis_orm is None:
            return None

        hypothesis_orm.rationale = hypothesis.rationale
        hypothesis_orm.status = hypothesis.status
        hypothesis_orm.assessment = hypothesis.assessment
        hypothesis_orm.confidence = hypothesis.confidence
        hypothesis_orm.updated_at = datetime.now(UTC)

        self._session.flush()

        return self._to_domain(hypothesis_orm)

    def link_evidence(self, evidence_link: HypothesisEvidenceLink) -> None:
        statement = insert(hypothesis_evidence).values(
            hypothesis_id=evidence_link.hypothesis_id,
            evidence_id=evidence_link.evidence_id,
            role=evidence_link.role,
            rationale=evidence_link.rationale,
        )

        self._session.execute(statement)
        self._session.flush()

    def update_evidence_link(self, evidence_link: HypothesisEvidenceLink) -> None:
        statement = (
            update(hypothesis_evidence)
            .where(
                hypothesis_evidence.c.hypothesis_id == evidence_link.hypothesis_id,
                hypothesis_evidence.c.evidence_id == evidence_link.evidence_id,
            )
            .values(
                role=evidence_link.role,
                rationale=evidence_link.rationale,
            )
        )

        self._session.execute(statement)
        self._session.flush()

    def list_evidence_links(self, hypothesis_id: UUID) -> list[HypothesisEvidenceLink]:

        statement = (
            select(hypothesis_evidence)
            .where(hypothesis_evidence.c.hypothesis_id == hypothesis_id)
            .order_by(hypothesis_evidence.c.evidence_id)
        )

        association_rows = self._session.execute(statement).mappings().all()

        return [HypothesisEvidenceLink(**dict(row)) for row in association_rows]

    def list_evidence_pairs_by_investigation(
        self,
        investigation_id: UUID,
    ) -> list[HypothesisEvidenceLink]:

        statement = (
            select(hypothesis_evidence)
            .join(
                HypothesisORM,
                hypothesis_evidence.c.hypothesis_id == HypothesisORM.hypothesis_id,
            )
            .where(HypothesisORM.investigation_id == investigation_id)
        )

        association_rows = self._session.execute(statement).mappings().all()

        return [HypothesisEvidenceLink(**dict(row)) for row in association_rows]

    @staticmethod
    def _to_domain(hypothesis_orm: HypothesisORM) -> HypothesisEntity:
        return HypothesisEntity(
            hypothesis_id=hypothesis_orm.hypothesis_id,
            investigation_id=hypothesis_orm.investigation_id,
            description=hypothesis_orm.description,
            rationale=hypothesis_orm.rationale,
            status=hypothesis_orm.status,
            assessment=hypothesis_orm.assessment,
            confidence=hypothesis_orm.confidence,
            created_at=HypothesisRepository._normalize_required_timestamp(
                hypothesis_orm.created_at
            ),
            updated_at=HypothesisRepository._normalize_required_timestamp(
                hypothesis_orm.updated_at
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
