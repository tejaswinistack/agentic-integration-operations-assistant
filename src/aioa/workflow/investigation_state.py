# defines the langgraph's working state throuout the AIOA investigation

from datetime import datetime
from typing import NotRequired, TypedDict
from uuid import UUID

from langchain_core.messages import AIMessage

from aioa.domain.hypothesis import Hypothesis, HypothesisEvidenceLink
from aioa.domain.incident import IncidentContext
from aioa.domain.investigation import InvestigationOutcome
from aioa.domain.tool_execution import ToolExecution
from aioa.llm.reasoning.response_processor import ProcessedModelResponse


# brief summary information of evidences till now,
# rather than holding the complete evidence payload throughout the runtime graph state.
class EvidenceSummary(TypedDict):
    evidence_id: UUID
    source: str
    observed_at: datetime | None
    summary: str
    correlation_ids: dict[str, str]


# defines runtime investigation state for the workflow for every investigation
class InvestigationState(TypedDict):
    # unique id identifying a specific investigation
    investigation_id: UUID

    # user provided original incident details
    incident_context: IncidentContext

    # evidence details summery collected till the current investigation stage
    # actual evidence payloads are available in persistance
    evidence_context: list[EvidenceSummary]

    # hypothesis details till the current investigation stage
    hypotheses: list[Hypothesis]

    # maintains list evidences associated with the hypothesis
    hypothesis_evidence_link: list[HypothesisEvidenceLink]

    # tracks unresolved investigation questions over al the loops till now
    investigation_gaps: list[str]

    # retains have recent tool executions for runtime | remaining available in persistance
    recent_tool_executions: list[ToolExecution]

    # tracks the number of investigation reasoning cycles
    iteration_count: int

    # retains the latest LLM response for subsequent workflow processing
    model_response: NotRequired[AIMessage]

    # retain processed model response
    processed_model_response: NotRequired[ProcessedModelResponse]

    # place holder for any error information
    failure_reason: NotRequired[str]

    # final investigation findings
    final_findings: NotRequired[str]

    # final investigation outcome
    investigation_outcome: NotRequired[InvestigationOutcome]
