
import json
from typing import Any

from aioa.domain.incident import IncidentContext
from aioa.workflow.state import EvidenceSummary, InvestigationState


# serialize incident context using pydantic json compatible dictionaly
def _serialize_incident_context(incident_context: IncidentContext) -> dict[str, Any]:
    return incident_context.model_dump(
        mode="json",
        exclude_none=True,
    )

# EvidenceSummary is a TypedDict, not a Pydantic model.
# explicitly convert UUID and datetime fields because json.dumps()
# cannot serialize these Python types natively.
def _serialize_evidence_summary(
    evidence: EvidenceSummary,
) -> dict[str, Any]:

    observed_at = evidence["observed_at"]

    return {
        "evidence_id": str(evidence["evidence_id"]),
        "source": evidence["source"],
        "observed_at": (
            observed_at.isoformat()
            if observed_at is not None
            else None
        ),
        "summary": evidence["summary"],
        "correlation_ids": evidence["correlation_ids"],
    }


def build_investigation_context(state: InvestigationState) -> str:
    ongoing_llm_context={
        "incident_context" : _serialize_incident_context(state["incident_context"]),
        "evidence_context": [
            _serialize_evidence_summary(evidence)
            for evidence in state["evidence_context"]
        ],
        "hypotheses": [
            hypothesis.model_dump(mode="json")
            for hypothesis in state["hypotheses"]
        ],
        "hypothesis_evidence_link": [
            link.model_dump(mode="json")
            for link in state["hypothesis_evidence_link"]
        ],
        "investigation_gaps": state["investigation_gaps"],
        "recent_tool_executions": [
            execution.model_dump(mode="json")
            for execution in state["recent_tool_executions"]
        ],
        }

    return json.dumps(ongoing_llm_context, indent=2)
    