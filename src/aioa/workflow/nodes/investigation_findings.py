from langgraph.runtime import Runtime

from aioa.llm.reasoning.model_output_schema import InvestigationDecision
from aioa.llm.reasoning.response_processor import ModelResponseType
from aioa.workflow.investigation_runtime_context import InvestigationRuntimeContext
from aioa.workflow.investigation_state import InvestigationState


def investigation_findings_node(
    state: InvestigationState,
    runtime: Runtime[InvestigationRuntimeContext],
) -> dict:

    processed_response = state.get("processed_model_response")

    if processed_response is None:
        raise ValueError("Processed model response is missing from investigation state.")

    # verify that the processed response is for investigation
    if processed_response.response_type != ModelResponseType.INVESTIGATION_RESPONSE:
        raise ValueError("Investigation node received an unsupported response type.")

    investigation_response = processed_response.investigation_response

    # verify if investigation response is available
    if investigation_response is None:
        raise ValueError("Investigation response is missing in Processed model response")

    # get investigation service instance
    investigation_service = runtime.context["investigation_service"]
    investigation_id = state["investigation_id"]

    # get hypotheses and evidence hypotheses link for current investigation
    # persists the model given hypothesis, investigation gaps,
    # investigation findings and outcome
    hypotheses, evidence_links = investigation_service.process_investigation_findings(
        investigation_id,
        investigation_response,
    )

    state_updates = {
        "hypotheses": hypotheses,
        "hypothesis_evidence_link": evidence_links,
        "investigation_gaps": investigation_response.investigation_gaps,
    }

    if investigation_response.decision == InvestigationDecision.COMPLETE:
        state_updates.update(
            {
                "final_findings": investigation_response.final_findings,
                "investigation_outcome": investigation_response.investigation_outcome,
            }
        )

    return state_updates
