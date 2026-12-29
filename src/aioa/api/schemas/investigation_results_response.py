from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from aioa.domain.hypothesis import (
    HypothesisAssessment,
    HypothesisConfidence,
    HypothesisEvidenceRole,
    HypothesisStatus,
)
from aioa.domain.investigation import InvestigationOutcome, InvestigationStatus


class InvestigationResultDetails(BaseModel):
    model_config = ConfigDict(extra="forbid")

    investigation_id: UUID
    display_id: str
    incident_description: str
    reference_id: str | None
    status: InvestigationStatus
    outcome: InvestigationOutcome | None
    final_findings: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    updated_at: datetime


class HypothesisResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hypothesis_id: UUID
    investigation_id: UUID
    description: str
    rationale: str
    status: HypothesisStatus
    assessment: HypothesisAssessment
    confidence: HypothesisConfidence
    created_at: datetime
    updated_at: datetime


class EvidenceResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: UUID
    investigation_id: UUID
    source: str
    payload: dict[str, Any]
    observed_at: datetime | None
    collected_at: datetime


class HypothesisEvidenceResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hypothesis_id: UUID
    evidence_id: UUID
    role: HypothesisEvidenceRole
    rationale: str


class InvestigationResultsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    investigation: InvestigationResultDetails
    hypotheses: list[HypothesisResult]
    evidence: list[EvidenceResult]
    hypothesis_evidence_links: list[HypothesisEvidenceResult]
