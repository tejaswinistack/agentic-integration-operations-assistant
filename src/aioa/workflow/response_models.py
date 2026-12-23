

from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from aioa.domain.hypothesis import (
    HypothesisAssessment,
    HypothesisConfidence,
    HypothesisEvidenceRole,
    HypothesisStatus,
)


# LLM's recommended next decision for the current investigation cycle.
class InvestigationDecision(StrEnum):
    INVESTIGATE = "INVESTIGATE"
    CONTINUE_ASSESSMENT = "CONTINUE_ASSESSMENT"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    COMPLETE = "COMPLETE"


# represents a new hypothesis proposed by the LLM.
class NewHypothesis(BaseModel):

    model_config = ConfigDict(extra="forbid")

    # temporary reference used to associate evidence with a newly proposed hypothesis.
    hypothesis_ref: str = Field(min_length=1)
    # Possible explanation for the reported incident.
    description: str = Field(min_length=1)
    # reasoning behind considering this explanation.
    rationale: str = Field(min_length=1)

    status: HypothesisStatus | None = None
    assessment: HypothesisAssessment | None = None
    confidence: HypothesisConfidence | None = None


# represents proposed changes to an existing hypothesis.
class HypothesisUpdate(BaseModel):

    model_config = ConfigDict(extra="forbid")

    # identifier of the hypothesis being updated
    hypothesis_id: UUID

    # Only supplied fields should be updated; omitted fields retain existing values.
    description: str | None = None
    rationale: str | None = None
    status: HypothesisStatus | None = None
    assessment: HypothesisAssessment | None = None
    confidence: HypothesisConfidence | None = None


# Represents the LLM-proposed relationship between an evidence record and a hypothesis.
# Each association must reference exactly one hypothesis.
class HypothesisEvidenceAssessment(BaseModel):

    model_config = ConfigDict(extra="forbid")

    #hypothesis_id for existing hypotheses or hypothesis_ref for newly proposed ones.
    hypothesis_id: UUID | None = None
    hypothesis_ref: str | None = Field(default=None, min_length=1)

    # Evidence record being associated with the hypothesis.
    evidence_id: UUID
    # indicates whether the evidence supports, contradicts or is neutral towards the hypothesis.
    role: HypothesisEvidenceRole
    # reasoning behind the evidence association.
    rationale: str = Field(min_length=1)

    # ensure exactly one hypothesis reference is provided
    @model_validator(mode="after")
    def validate_hypothesis_reference(self) -> HypothesisEvidenceAssessment:
        if (self.hypothesis_id is None) == (self.hypothesis_ref is None):
            raise ValueError(
                "Exactly one of hypothesis_id or hypothesis_ref must be provided."
            )

        return self


# structured reasoning output returned by the LLM for an investigation cycle.
class InvestigationResponse(BaseModel):

    model_config = ConfigDict(extra="forbid")

    # Overall recommended investigation decision and its reasoning.
    decision: InvestigationDecision
    rationale: str = Field(min_length=1)

    new_hypotheses: list[NewHypothesis] = Field(default_factory=list)
    hypothesis_updates: list[HypothesisUpdate] = Field(default_factory=list)
    hypothesis_evidence_links: list[HypothesisEvidenceAssessment] = Field(
        default_factory=list
    )
    investigation_gaps: list[str] = Field(default_factory=list)