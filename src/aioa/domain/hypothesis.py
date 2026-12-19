# defines the domain model for investigation hypotheses and their assessments

from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


# defines hypothesis lifecycle statuses
class HypothesisStatus(StrEnum):
    ACTIVE = "ACTIVE"
    CLOSED = "CLOSED"
    SUPERSEDED = "SUPERSEDED"


# defines how available evidence assesses a hypothesis
class HypothesisAssessment(StrEnum):
    UNASSESSED = "UNASSESSED"
    SUPPORTED = "SUPPORTED"
    CONTRADICTED = "CONTRADICTED"
    MIXED = "MIXED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


# defines qualitative confidence levels
class HypothesisConfidence(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    UNKNOWN = "UNKNOWN"


# defines how an evidence record relates to a hypothesis
class HypothesisEvidenceRole(StrEnum):
    SUPPORTING = "SUPPORTING"
    CONTRADICTING = "CONTRADICTING"
    NEUTRAL = "NEUTRAL"


# represents the relationship between a hypothesis and an evidence record
class HypothesisEvidenceLink(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hypothesis_id: UUID
    evidence_id: UUID
    role: HypothesisEvidenceRole
    rationale: str

    # validate rationale and remove surrounding whitespace
    @field_validator("rationale")
    @classmethod
    def validate_rationale(cls, value: str) -> str:
        normalized_value = value.strip()

        if not normalized_value:
            raise ValueError("Evidence link rationale can't be empty")

        return normalized_value


# pydantic model defining the Hypothesis contract
class Hypothesis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # identifies the individual hypothesis
    hypothesis_id: UUID

    # identifies the investigation associated with this hypothesis
    investigation_id: UUID

    # describes the possible explanation being investigated
    description: str

    # captures why this hypothesis is being considered
    rationale: str

    # defines the current hypothesis lifecycle status
    status: HypothesisStatus = HypothesisStatus.ACTIVE

    # captures the evidence-based assessment
    assessment: HypothesisAssessment = HypothesisAssessment.UNASSESSED

    # captures the qualitative confidence level
    confidence: HypothesisConfidence = HypothesisConfidence.UNKNOWN

    # captures when the hypothesis was created
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    # captures when the hypothesis was last updated
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    # define validator for description and rationale | Must not be empty or whitespace-only
    @field_validator("description", "rationale")
    @classmethod
    def validate_text_fields(cls, value: str) -> str:

        normalized_value = value.strip()

        if not normalized_value:
            raise ValueError("Hypothesis text fields can't be empty")
        else:
            return normalized_value

    # define validator for timestamps | Must be timezone-aware and normalized to UTC
    @field_validator("created_at", "updated_at")
    @classmethod
    def validate_timestamps(cls, value: datetime) -> datetime:

        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Hypothesis timestamps must be timezone-aware")
        else:
            return value.astimezone(UTC)
