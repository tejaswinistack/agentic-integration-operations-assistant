# defines the association table between hypotheses and evidence records

from sqlalchemy import (
    Column,
    ForeignKey,
    Table,
    Text,
    Uuid,
)
from sqlalchemy import Enum as SQLAlchemyEnum

from aioa.domain.hypothesis import HypothesisEvidenceRole
from aioa.persistence.models.base import Base

# defines the many-to-many association table
hypothesis_evidence = Table(
    "hypothesis_evidence",
    Base.metadata,
    # identifies the associated hypothesis
    Column(
        "hypothesis_id",
        Uuid(as_uuid=True),
        ForeignKey("hypotheses.hypothesis_id", ondelete="RESTRICT"),
        primary_key=True,
    ),
    # identifies the associated evidence record
    Column(
        "evidence_id",
        Uuid(as_uuid=True),
        ForeignKey("evidence_records.evidence_id", ondelete="RESTRICT"),
        primary_key=True,
    ),
    # defines how the evidence relates to the hypothesis
    Column(
        "role",
        SQLAlchemyEnum(
            HypothesisEvidenceRole,
            name="hypothesis_evidence_role",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda enum_type: [item.value for item in enum_type],
        ),
        nullable=False,
    ),
    # explains why the evidence has this relationship with the hypothesis
    Column(
        "rationale",
        Text,
        nullable=False,
    ),
)
