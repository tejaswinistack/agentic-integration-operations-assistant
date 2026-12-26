from typing import cast
from uuid import UUID

from langchain_openai.chat_models import ChatOpenAI
from langgraph.graph.state import CompiledStateGraph

from aioa.application.services.investigation_service import InvestigationService
from aioa.application.services.tool_execution_service import ToolExecutionService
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

        # invloke the compiled graph
        result = cast(
            InvestigationState,
            self._graph.invoke(
                input=initial_state,
                context=runtime_context,
            ),
        )

        print(f"Starting investigation: {investigation_id}")
        print(result)

        return result
