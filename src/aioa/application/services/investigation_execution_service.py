from typing import cast
from uuid import UUID

from langchain_core.runnables import RunnableConfig
from langchain_openai.chat_models import ChatOpenAI
from langgraph.graph.state import CompiledStateGraph

from aioa.application.services.investigation_service import InvestigationService
from aioa.application.services.tool_execution_service import ToolExecutionService
from aioa.config.settings import get_settings
from aioa.domain.investigation import InvestigationOutcome, InvestigationStatus
from aioa.workflow.investigation_runtime_context import InvestigationRuntimeContext
from aioa.workflow.investigation_state import InvestigationState


class InvestigationExecutionService:
    # constructor to initialize the current investigation componenets
    def __init__(
        self,
        investigation_service: InvestigationService,
        graph: CompiledStateGraph[
            InvestigationState,
            InvestigationRuntimeContext,
            InvestigationState,
            InvestigationState,
        ],
        llm: ChatOpenAI,
        tool_execution_service: ToolExecutionService,
    ) -> None:
        self._investigation_service = investigation_service
        self._graph = graph
        self._llm = llm
        self._tool_execution_service = tool_execution_service
        self._settings = get_settings()

    def execute_investigation(self, investigation_id: UUID) -> InvestigationState:

        # fetch current investigated id details from persistance
        investigation = self._investigation_service.get_investigation(
            investigation_id=investigation_id
        )

        if investigation is None:
            raise ValueError(f"Investigation not found: {investigation_id}")

        # investigation lifecycle update | investigation starte before graph invokation
        updated_investigation = self._investigation_service.update_investigation_status(
            investigation_id=investigation_id,
            status=InvestigationStatus.IN_PROGRESS,
        )

        if updated_investigation is None:
            raise ValueError(f"Unable to update investigation status: {investigation_id}")

        # initialze the grapg investigation state
        initial_state: InvestigationState = {
            "investigation_id": investigation.investigation_id,
            "incident_context": investigation.incident_context,
            "evidence_context": [],
            "hypotheses": [],
            "hypothesis_evidence_link": [],
            "investigation_gaps": [],
            "recent_tool_executions": [],
            "iteration_count": 0,
        }

        # initialize the runctime context for current investigation
        runtime_context: InvestigationRuntimeContext = {
            "llm": self._llm,
            "tool_execution_service": self._tool_execution_service,
            "investigation_service": self._investigation_service,
            "settings": self._settings,
        }

        # set thread_id as config item | will be used during checkpointing
        config: RunnableConfig = {"configurable": {"thread_id": investigation.thread_id}}

        try:
            # invloke the compiled graph
            result = cast(
                InvestigationState,
                self._graph.invoke(
                    input=initial_state,
                    config=config,
                    context=runtime_context,
                ),
            )
        except Exception as exc:
            # record graph execution failure
            self._investigation_service.update_investigation_status(
                investigation_id=investigation_id,
                status=InvestigationStatus.FAILED,
                failure_reason=str(exc),
                final_findings=(
                    "The investigation could not be completed due to an "
                    "unexpected execution error. Previously persisted "
                    "evidence and hypotheses have been retained. "
                    "The investigation outcome is inconclusive."
                ),
                outcome=InvestigationOutcome.INCONCLUSIVE,
            )
            raise

        # verify graph completion status and update corresponding state info

        # invalid model response or invalid tool call
        if result.get("failure_reason") is not None:
            completed_investigation = self._investigation_service.update_investigation_status(
                investigation_id=investigation_id,
                status=InvestigationStatus.FAILED,
                failure_reason=result["failure_reason"],
                final_findings=(
                    "The investigation could not be completed because the model "
                    "produced an invalid response that could not be processed or "
                    "executed. Previously persisted evidence and hypotheses have "
                    "been retained. The investigation outcome is inconclusive."
                ),
                outcome=InvestigationOutcome.INCONCLUSIVE,
            )

        # LLM successfully completed the investigation
        elif result.get("investigation_outcome") is not None:
            final_findings = result["final_findings"]

            # Add iteration limit notice when final assessment was required
            if result["iteration_count"] >= self._settings.max_investigation_iterations:
                final_findings = (
                    "The investigation reached the configured maximum reasoning "
                    f"iterations ({self._settings.max_investigation_iterations}). "
                    "A final assessment was performed using the evidence collected "
                    "so far.\n\n"
                    f"{final_findings}"
                )

            completed_investigation = self._investigation_service.update_investigation_status(
                investigation_id=investigation_id,
                status=InvestigationStatus.COMPLETED,
                final_findings=final_findings,
                outcome=result["investigation_outcome"],
            )

        # maximum investigation iterations reached
        elif result["iteration_count"] >= self._settings.max_investigation_iterations:
            completed_investigation = self._investigation_service.update_investigation_status(
                investigation_id=investigation_id,
                status=InvestigationStatus.COMPLETED,
                final_findings=(
                    "The investigation reached the configured maximum reasoning "
                    "iterations before establishing a conclusive root cause. "
                    "Evidence and hypotheses collected during the investigation "
                    "have been retained. The investigation outcome is inconclusive."
                ),
                outcome=InvestigationOutcome.INCONCLUSIVE,
            )

        else:
            completed_investigation = self._investigation_service.update_investigation_status(
                investigation_id=investigation_id,
                status=InvestigationStatus.FAILED,
                failure_reason=(
                    "Investigation graph terminated without a final outcome, "
                    "failure reason, or iteration limit being reached."
                ),
                final_findings=(
                    "The investigation could not be completed because the "
                    "workflow terminated unexpectedly. Previously persisted "
                    "evidence and hypotheses have been retained. "
                    "The investigation outcome is inconclusive."
                ),
                outcome=InvestigationOutcome.INCONCLUSIVE,
            )

        if completed_investigation is None:
            raise ValueError(f"Unable to complete investigation: {investigation_id}")

        return result
