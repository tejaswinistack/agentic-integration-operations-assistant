from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from aioa.domain.hypothesis import (
    HypothesisAssessment,
    HypothesisConfidence,
    HypothesisEvidenceRole,
    HypothesisStatus,
)
from aioa.domain.investigation import InvestigationOutcome


# LLM's recommended next decision for the current investigation cycle.
class InvestigationDecision(StrEnum):
    """Recommended next decision for the current investigation cycle.

    INVESTIGATE: Additional operational evidence is required to investigate
        the incident or evaluate existing hypotheses. Retrieve the required
        evidence using available investigation tools.

    CONTINUE_ASSESSMENT: Existing evidence requires further correlation,
        evaluation, or hypothesis reassessment before deciding next steps.

    INSUFFICIENT_EVIDENCE: Current evidence is insufficient to support a
        reliable conclusion, but further investigation or assessment may
        still be possible. This is not a completion decision.

    COMPLETE: Investigation is ready to conclude and produce final_findings
        and an investigation_outcome (ROOT_CAUSE_IDENTIFIED,
        PARTIAL_FINDINGS, or INCONCLUSIVE).
    """

    INVESTIGATE = "INVESTIGATE"
    CONTINUE_ASSESSMENT = "CONTINUE_ASSESSMENT"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    COMPLETE = "COMPLETE"


# represents a new hypothesis proposed by the LLM.
class NewHypothesis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # temporary reference used to associate evidence with a newly proposed hypothesis.
    hypothesis_ref: str = Field(
        min_length=1,
        description=(
            "Unique temporary reference assigned to a newly proposed hypothesis, "
            'using a descriptive value such as "new_hypothesis_1", not a UUID. '
            "Use this exact reference only to associate evidence with this hypothesis "
            "through hypothesis_ref in hypothesis_evidence_links within the same "
            "InvestigationResponse. Do not use it for existing hypotheses, "
            "hypothesis_updates, or subsequent investigation cycles. "
            "The application maps this reference to a generated hypothesis_id "
            "when persisting the hypothesis and its evidence associations."
        ),
    )

    # Possible explanation for the reported incident.
    description: str = Field(
        min_length=1,
        description=(
            "A clear, specific statement of a single possible explanation for the "
            "reported incident. Describe one suspected cause or failure mechanism, "
            "rather than combining multiple independent explanations, restating "
            "incident symptoms, or listing observed evidence."
        ),
    )
    # reasoning behind considering this explanation.
    rationale: str = Field(
        min_length=1,
        description=(
            "Explain why this possible explanation is being considered, based on "
            "the incident context and available evidence. Identify the observations "
            "or relationships that make it plausible; do not present the hypothesis "
            "as confirmed."
        ),
    )

    status: HypothesisStatus | None = Field(
        default=None,
        description=(
            "Initial lifecycle status of the newly proposed hypothesis. "
            "Use ACTIVE when the hypothesis is to be investigated. "
            "Do not use CLOSED or SUPERSEDED for a newly proposed hypothesis."
        ),
    )

    assessment: HypothesisAssessment | None = Field(
        default=None,
        description=(
            "Optional initial assessment of the newly proposed hypothesis based "
            "on the evidence currently available. Use UNASSESSED when evidence has "
            "not yet been evaluated sufficiently. Do not assign SUPPORTED or "
            "CONTRADICTED without relevant evidence."
        ),
    )

    confidence: HypothesisConfidence | None = Field(
        default=None,
        description=(
            "Optional confidence level in the initial assessment of the newly "
            "proposed hypothesis, based on the strength and quality of available "
            "evidence. Use UNKNOWN when confidence cannot yet be established."
        ),
    )

    @field_validator("hypothesis_ref", "description", "rationale")
    @classmethod
    def validate_non_empty_text(cls, value: str) -> str:
        normalized_value = value.strip()

        if not normalized_value:
            raise ValueError("Value can't be empty or whitespace only")

        return normalized_value


# represents proposed changes to an existing hypothesis.
class HypothesisUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # identifier of the hypothesis being updated
    hypothesis_id: UUID = Field(
        description=(
            "Persistent identifier of an existing hypothesis in the current "
            "investigation. Use the exact hypothesis_id provided in the "
            "investigation context to identify which hypothesis to update. "
            "Do not use hypothesis_ref, which is reserved for newly proposed "
            "hypotheses in the current response."
        ),
    )

    # Only supplied fields should be updated; omitted fields retain existing values.
    rationale: str | None = Field(
        default=None,
        description=(
            "Optional updated explanation of why the existing hypothesis remains "
            "plausible in light of the latest investigation context and available "
            "evidence. Provide a revised rationale only when the assessment or "
            "understanding of the hypothesis has meaningfully changed. Otherwise, "
            "omit this field to retain the existing rationale."
        ),
    )

    status: HypothesisStatus | None = Field(
        default=None,
        description=(
            "Optional updated lifecycle status of the existing hypothesis. "
            "Use ACTIVE while it remains under investigation, CLOSED when it is "
            "no longer being pursued, or SUPERSEDED when it is replaced by a new "
            "hypothesis representing a materially different explanation. "
            "Omit this field when its lifecycle status has not changed."
        ),
    )

    assessment: HypothesisAssessment | None = Field(
        default=None,
        description=(
            "Optional updated assessment of the existing hypothesis based on "
            "the latest available evidence. Use SUPPORTED when evidence supports "
            "the hypothesis, CONTRADICTED when evidence argues against it, MIXED "
            "when evidence provides both supporting and contradicting indications, "
            "or INSUFFICIENT_EVIDENCE when the available evidence cannot establish "
            "a meaningful assessment. Use UNASSESSED only when the hypothesis "
            "has not yet been evaluated. Omit this field when its assessment "
            "has not changed."
        ),
    )

    confidence: HypothesisConfidence | None = Field(
        default=None,
        description=(
            "Optional updated confidence level in the current assessment of the "
            "existing hypothesis, based on the strength, quality and consistency "
            "of the available evidence. Use LOW when evidence provides weak "
            "support for the assessment, MEDIUM when evidence provides reasonable "
            "but not conclusive support, HIGH when evidence provides strong and "
            "consistent support, or UNKNOWN when confidence cannot be established. "
            "Omit this field when the confidence level has not changed."
        ),
    )

    @field_validator("rationale")
    @classmethod
    def validate_rationale(cls, value: str | None) -> str | None:
        if value is None:
            return None

        normalized_value = value.strip()

        if not normalized_value:
            raise ValueError("Hypothesis update rationale can't be empty")

        return normalized_value


# Represents the LLM-proposed relationship between an evidence record and a hypothesis.
# Each association must reference exactly one hypothesis.
class HypothesisEvidenceAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # hypothesis_id for existing hypotheses or hypothesis_ref for newly proposed ones.
    hypothesis_id: UUID | None = Field(
        default=None,
        description=(
            "Persistent identifier of an existing hypothesis in the current "
            "investigation. Use the exact hypothesis_id provided in the "
            "investigation context when associating evidence with an existing "
            "hypothesis. Leave unset when the evidence relates to a newly proposed "
            "hypothesis; use hypothesis_ref instead."
        ),
    )

    hypothesis_ref: str | None = Field(
        default=None,
        min_length=1,
        description=(
            "A unique, response-local reference generated by the model for a "
            "newly proposed hypothesis. When associating evidence with that "
            "hypothesis, reuse the exact same hypothesis_ref provided in "
            "new_hypotheses. Do not use this field for an existing hypothesis; "
            "use hypothesis_id instead."
        ),
    )

    # Evidence record being associated with the hypothesis.
    evidence_id: UUID = Field(
        description=(
            "Persistent identifier of an existing evidence record in the current "
            "investigation. Use the exact evidence_id provided in the investigation "
            "context for the evidence being associated with the referenced "
            "hypothesis. Do not invent or modify evidence identifiers."
        ),
    )

    # indicates whether the evidence supports, contradicts or is neutral towards the hypothesis.
    role: HypothesisEvidenceRole = Field(
        description=(
            "How the specific evidence record relates to the referenced hypothesis. "
            "Use SUPPORTING when the evidence provides an indication in favour of "
            "the hypothesis, CONTRADICTING when it provides an indication against "
            "the hypothesis, or NEUTRAL when the evidence is relevant but does not "
            "meaningfully support or contradict it. Assess the relationship based "
            "on the evidence itself, not merely on its correlation with the incident."
        ),
    )

    # reasoning behind the evidence association.
    rationale: str = Field(
        min_length=1,
        description=(
            "Explain why this specific evidence supports, contradicts, or is "
            "neutral toward the referenced hypothesis. Identify the relevant "
            "observation in the evidence and explain its relationship to the "
            "hypothesis. Do not merely restate the evidence summary or the "
            "hypothesis description."
        ),
    )

    @field_validator("hypothesis_ref", "rationale")
    @classmethod
    def validate_non_empty_text(cls, value: str | None) -> str | None:
        if value is None:
            return None

        normalized_value = value.strip()

        if not normalized_value:
            raise ValueError("Value can't be empty or whitespace only")

        return normalized_value

    # ensure exactly one hypothesis reference is provided
    @model_validator(mode="after")
    def validate_hypothesis_reference(self) -> HypothesisEvidenceAssessment:
        if (self.hypothesis_id is None) == (self.hypothesis_ref is None):
            raise ValueError("Exactly one of hypothesis_id or hypothesis_ref must be provided.")

        return self


# structured reasoning output returned by the LLM for an investigation cycle.
class InvestigationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Overall recommended investigation decision and its reasoning.
    decision: InvestigationDecision = Field(
        description=(
            "Recommended next decision for the current investigation cycle. "
            "Choose exactly one of the following:\n"
            "- INVESTIGATE: Additional operational evidence is required to "
            "investigate the incident or evaluate existing hypotheses. Retrieve "
            "the required evidence using available investigation tools.\n"
            "- CONTINUE_ASSESSMENT: Existing evidence requires further correlation, "
            "evaluation, or hypothesis reassessment before deciding next steps.\n"
            "- INSUFFICIENT_EVIDENCE: Current evidence is insufficient to support "
            "a reliable conclusion, but further investigation or assessment may "
            "still be possible. This is not a completion decision.\n"
            "- COMPLETE: Investigation is ready to conclude and produce "
            "final_findings and an investigation_outcome."
        ),
    )

    rationale: str = Field(
        min_length=1,
        description=(
            "Explain the reasoning behind the selected investigation decision "
            "based on the current incident context, available evidence, "
            "hypothesis assessments and remaining investigation gaps. Explain "
            "why the selected decision is appropriate at this stage and identify "
            "the relevant evidence or unresolved questions supporting that "
            "decision. Do not merely restate the decision."
        ),
    )

    new_hypotheses: list[NewHypothesis] = Field(
        default_factory=list,
        description=(
            "New, distinct hypotheses proposed during the current investigation "
            "based on the incident context and available evidence. Propose a "
            "hypothesis only when it represents a plausible explanation that is "
            "not already represented by an existing hypothesis in the investigation "
            "context. Do not create duplicate hypotheses or create a new hypothesis "
            "merely because additional evidence has been discovered. When new "
            "evidence changes the assessment of an existing hypothesis, use "
            "hypothesis_updates instead. When a materially different explanation "
            "emerges, propose it as a new hypothesis and use hypothesis_updates "
            "to mark the previous hypothesis as SUPERSEDED where appropriate. "
            "Return an empty list when no new hypothesis is warranted."
        ),
    )
    hypothesis_updates: list[HypothesisUpdate] = Field(
        default_factory=list,
        description=(
            "Updates to existing hypotheses in the current investigation. "
            "Use the exact hypothesis_id provided in the investigation context "
            "to identify each hypothesis. Update only the fields whose values "
            "have meaningfully changed based on the latest investigation context "
            "and available evidence. Use rationale, status, assessment and "
            "confidence to communicate the relevant changes. Do not create a "
            "new hypothesis through this field or modify an existing hypothesis "
            "description. For a materially different explanation, use "
            "new_hypotheses and mark the previous hypothesis as SUPERSEDED "
            "where appropriate. Omit unchanged fields so their existing values "
            "are retained. Return an empty list when no existing hypothesis "
            "requires an update."
        ),
    )

    hypothesis_evidence_links: list[HypothesisEvidenceAssessment] = Field(
        default_factory=list,
        description=(
            "Evidence-to-hypothesis associations identified during the current "
            "investigation. Associate relevant evidence records with existing "
            "or newly proposed hypotheses. Use hypothesis_id for an existing "
            "hypothesis and hypothesis_ref for a newly proposed hypothesis. "
            "Reference only evidence records available in the current "
            "investigation context. For each association, identify whether the "
            "evidence supports, contradicts, or is neutral toward the hypothesis, "
            "and provide a rationale explaining the relationship. Do not treat "
            "mere correlation with the incident as evidence supporting a "
            "hypothesis. Return an empty list when no new evidence associations "
            "are warranted."
        ),
    )

    investigation_gaps: list[str] = Field(
        default_factory=list,
        description=(
            "The complete list of currently unresolved questions or information "
            "gaps that prevent the investigation from reaching a reliable "
            "conclusion. Include gaps that remain unresolved from previous "
            "investigation cycles and any newly identified gaps. Remove gaps "
            "that have been resolved based on the available evidence. Return "
            "the complete current list on every response, not only newly "
            "identified gaps. Return an empty list when no unresolved "
            "investigation gaps remain."
        ),
    )

    final_findings: str | None = Field(
        default=None,
        description=(
            "Final summary of the investigation findings, provided only when "
            "the investigation decision is COMPLETE. Summarize the conclusions "
            "established from the collected evidence, including the identified "
            "root cause where supported, relevant supporting evidence, and any "
            "remaining uncertainty or limitations. Do not present unverified "
            "hypotheses as established findings. Provide this field when "
            "completing the investigation; otherwise, leave it unset."
        ),
    )

    investigation_outcome: InvestigationOutcome | None = Field(
        default=None,
        description=(
            "Final outcome classification of the investigation. Provide this "
            "field only when decision is COMPLETE. Choose ROOT_CAUSE_IDENTIFIED "
            "when the available evidence establishes the incident's root cause. "
            "Choose PARTIAL_FINDINGS when meaningful findings have been established "
            "but the complete root cause remains unresolved. Choose INCONCLUSIVE "
            "when the available evidence is insufficient to establish a reliable "
            "conclusion. The outcome must accurately reflect the final_findings "
            "and the strength of the supporting evidence. Leave this field unset "
            "for all non-completion decisions."
        ),
    )

    @field_validator("rationale")
    @classmethod
    def validate_rationale(cls, value: str) -> str:
        normalized_value = value.strip()

        if not normalized_value:
            raise ValueError("Investigation rationale can't be empty or whitespace only")

        return normalized_value

    @model_validator(mode="after")
    def validate_final_findings(self) -> InvestigationResponse:
        if self.decision == InvestigationDecision.COMPLETE:
            if not self.final_findings or not self.final_findings.strip():
                raise ValueError("Final findings are required when investigation is complete.")

            if self.investigation_outcome is None:
                raise ValueError(
                    "Investigation outcome is required when investigation is complete."
                )

        elif self.final_findings is not None or self.investigation_outcome is not None:
            raise ValueError(
                "Final findings and outcome are only allowed when investigation is complete."
            )

        return self
