from typing import cast
from uuid import UUID

from langchain_openai.chat_models import ChatOpenAI
from langgraph.graph.state import CompiledStateGraph

from aioa.application.services.investigation_service import InvestigationService
from aioa.application.services.tool_execution_service import ToolExecutionService
from aioa.domain.investigation import InvestigationStatus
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
        }

        try:
            # invloke the compiled graph
            result = cast(
                InvestigationState,
                self._graph.invoke(
                    input=initial_state,
                    context=runtime_context,
                ),
            )
        except Exception as exc:
            # record graph execution failure
            self._investigation_service.update_investigation_status(
                investigation_id=investigation_id,
                status=InvestigationStatus.FAILED,
                failure_reason=str(exc),
            )
            raise

        # mark execution as co,pleted successfully
        completed_investigation = self._investigation_service.update_investigation_status(
            investigation_id=investigation_id,
            status=InvestigationStatus.COMPLETED,
        )

        if completed_investigation is None:
            raise ValueError(f"Unable to complete investigation: {investigation_id}")

        return result
