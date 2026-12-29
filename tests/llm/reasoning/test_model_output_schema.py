from uuid import uuid4

import pytest
from pydantic import ValidationError

from aioa.domain.hypothesis import (
    HypothesisAssessment,
    HypothesisConfidence,
    HypothesisEvidenceRole,
    HypothesisStatus,
)
from aioa.domain.investigation import InvestigationOutcome
from aioa.llm.reasoning.model_output_schema import (
    HypothesisEvidenceAssessment,
    HypothesisUpdate,
    InvestigationDecision,
    InvestigationResponse,
    NewHypothesis,
)


def test_investigation_response_accepts_valid_decision() -> None:
    response = InvestigationResponse(
        decision=InvestigationDecision.INVESTIGATE,
        rationale="Additional evidence is required to evaluate the possible causes.",
    )

    assert response.decision == InvestigationDecision.INVESTIGATE
    assert response.rationale
    assert response.new_hypotheses == []
    assert response.hypothesis_updates == []
    assert response.hypothesis_evidence_links == []
    assert response.investigation_gaps == []


def test_investigation_response_accepts_all_decision_values() -> None:
    for decision in InvestigationDecision:
        data = {
            "decision": decision,
            "rationale": "Testing investigation decision.",
        }

        if decision == InvestigationDecision.COMPLETE:
            data["final_findings"] = "The root cause was identified."
            data["investigation_outcome"] = InvestigationOutcome.ROOT_CAUSE_IDENTIFIED

        response = InvestigationResponse.model_validate(data)

        assert response.decision == decision


def test_investigation_response_rejects_invalid_decision() -> None:
    with pytest.raises(ValidationError):
        InvestigationResponse.model_validate(
            {
                "decision": "INVALID_DECISION",
                "rationale": "Testing invalid decision.",
            }
        )


def test_new_hypothesis_accepts_required_fields() -> None:
    hypothesis = NewHypothesis(
        hypothesis_ref="H1",
        description="Backend response delays are causing API timeouts.",
        rationale="Gateway logs indicate backend response delays.",
    )

    assert hypothesis.hypothesis_ref == "H1"
    assert hypothesis.description == "Backend response delays are causing API timeouts."
    assert hypothesis.rationale == "Gateway logs indicate backend response delays."

    assert hypothesis.status is None
    assert hypothesis.assessment is None
    assert hypothesis.confidence is None


def test_new_hypothesis_accepts_optional_assessment_fields() -> None:
    hypothesis = NewHypothesis(
        hypothesis_ref="H1",
        description="Backend response delays are causing API timeouts.",
        rationale="Gateway logs indicate backend response delays.",
        status=HypothesisStatus.ACTIVE,
        assessment=HypothesisAssessment.SUPPORTED,
        confidence=HypothesisConfidence.MEDIUM,
    )

    assert hypothesis.status == HypothesisStatus.ACTIVE
    assert hypothesis.assessment == HypothesisAssessment.SUPPORTED
    assert hypothesis.confidence == HypothesisConfidence.MEDIUM


@pytest.mark.parametrize(
    "field",
    ["hypothesis_ref", "description", "rationale"],
)
def test_new_hypothesis_rejects_empty_required_fields(field: str) -> None:
    data = {
        "hypothesis_ref": "H1",
        "description": "Backend response delays are causing API timeouts.",
        "rationale": "Gateway logs indicate backend response delays.",
    }
    data[field] = ""

    with pytest.raises(ValidationError):
        NewHypothesis.model_validate(data)


def test_hypothesis_update_accepts_partial_update() -> None:
    hypothesis_id = uuid4()

    update = HypothesisUpdate(
        hypothesis_id=hypothesis_id,
        assessment=HypothesisAssessment.SUPPORTED,
        confidence=HypothesisConfidence.HIGH,
    )

    assert update.hypothesis_id == hypothesis_id
    assert update.assessment == HypothesisAssessment.SUPPORTED
    assert update.confidence == HypothesisConfidence.HIGH

    assert update.model_dump(exclude_unset=True) == {
        "hypothesis_id": hypothesis_id,
        "assessment": HypothesisAssessment.SUPPORTED,
        "confidence": HypothesisConfidence.HIGH,
    }


def test_hypothesis_update_rejects_invalid_hypothesis_id() -> None:
    with pytest.raises(ValidationError):
        HypothesisUpdate.model_validate(
            {
                "hypothesis_id": "invalid-uuid",
                "assessment": HypothesisAssessment.SUPPORTED,
            }
        )


def test_evidence_assessment_accepts_existing_hypothesis_reference() -> None:
    hypothesis_id = uuid4()
    evidence_id = uuid4()

    assessment = HypothesisEvidenceAssessment(
        hypothesis_id=hypothesis_id,
        evidence_id=evidence_id,
        role=HypothesisEvidenceRole.SUPPORTING,
        rationale="Gateway logs show backend response timeouts.",
    )

    assert assessment.hypothesis_id == hypothesis_id
    assert assessment.hypothesis_ref is None
    assert assessment.evidence_id == evidence_id


def test_evidence_assessment_accepts_new_hypothesis_reference() -> None:
    evidence_id = uuid4()

    assessment = HypothesisEvidenceAssessment(
        hypothesis_ref="H1",
        evidence_id=evidence_id,
        role=HypothesisEvidenceRole.CONTRADICTING,
        rationale="The gateway logs show successful backend responses.",
    )

    assert assessment.hypothesis_id is None
    assert assessment.hypothesis_ref == "H1"
    assert assessment.evidence_id == evidence_id


def test_evidence_assessment_rejects_both_hypothesis_references() -> None:
    with pytest.raises(ValidationError):
        HypothesisEvidenceAssessment(
            hypothesis_id=uuid4(),
            hypothesis_ref="H1",
            evidence_id=uuid4(),
            role=HypothesisEvidenceRole.SUPPORTING,
            rationale="Evidence supports the hypothesis.",
        )


def test_evidence_assessment_rejects_missing_hypothesis_reference() -> None:
    with pytest.raises(ValidationError):
        HypothesisEvidenceAssessment(
            evidence_id=uuid4(),
            role=HypothesisEvidenceRole.SUPPORTING,
            rationale="Evidence supports the hypothesis.",
        )


def test_evidence_assessment_rejects_empty_hypothesis_reference() -> None:
    with pytest.raises(ValidationError):
        HypothesisEvidenceAssessment(
            hypothesis_ref="",
            evidence_id=uuid4(),
            role=HypothesisEvidenceRole.SUPPORTING,
            rationale="Evidence supports the hypothesis.",
        )


def test_investigation_response_accepts_combined_hypothesis_changes() -> None:
    existing_hypothesis_id = uuid4()
    evidence_id = uuid4()

    response = InvestigationResponse(
        decision=InvestigationDecision.INVESTIGATE,
        rationale="New evidence supports an existing hypothesis and reveals another cause.",
        new_hypotheses=[
            NewHypothesis(
                hypothesis_ref="H2",
                description="The latest deployment introduced a regression.",
                rationale="Errors appeared after the latest deployment.",
            )
        ],
        hypothesis_updates=[
            HypothesisUpdate(
                hypothesis_id=existing_hypothesis_id,
                assessment=HypothesisAssessment.SUPPORTED,
                confidence=HypothesisConfidence.MEDIUM,
            )
        ],
        hypothesis_evidence_links=[
            HypothesisEvidenceAssessment(
                hypothesis_id=existing_hypothesis_id,
                evidence_id=evidence_id,
                role=HypothesisEvidenceRole.SUPPORTING,
                rationale="Gateway evidence supports the existing hypothesis.",
            ),
            HypothesisEvidenceAssessment(
                hypothesis_ref="H2",
                evidence_id=evidence_id,
                role=HypothesisEvidenceRole.NEUTRAL,
                rationale="This evidence does not yet establish a deployment relationship.",
            ),
        ],
        investigation_gaps=["Deployment impact requires further verification."],
    )

    assert len(response.new_hypotheses) == 1
    assert len(response.hypothesis_updates) == 1
    assert len(response.hypothesis_evidence_links) == 2
    assert len(response.investigation_gaps) == 1


def test_investigation_response_rejects_unexpected_fields() -> None:
    with pytest.raises(ValidationError):
        InvestigationResponse.model_validate(
            {
                "decision": InvestigationDecision.INVESTIGATE,
                "rationale": "Additional evidence is required.",
                "unexpected_field": "Not part of the response contract.",
            }
        )


@pytest.mark.parametrize(
    ("rationale", "expected"),
    [
        ("Updated rationale", "Updated rationale"),
        ("  Updated rationale  ", "Updated rationale"),
        (None, None),
    ],
)
def test_hypothesis_update_accepts_valid_rationale(
    rationale: str | None,
    expected: str | None,
) -> None:
    update = HypothesisUpdate(
        hypothesis_id=uuid4(),
        rationale=rationale,
    )

    assert update.rationale == expected


@pytest.mark.parametrize("rationale", ["", "   ", "\t\n"])
def test_hypothesis_update_rejects_empty_rationale(rationale: str) -> None:
    with pytest.raises(ValidationError):
        HypothesisUpdate(
            hypothesis_id=uuid4(),
            rationale=rationale,
        )
