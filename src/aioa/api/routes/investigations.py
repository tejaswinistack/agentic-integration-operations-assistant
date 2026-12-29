from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request, status

from aioa.api.schemas.investigation_acknowledgement import InvestigationAcknowledgement
from aioa.api.schemas.investigation_list_response import (
    InvestigationListItem,
    InvestigationListResponse,
)
from aioa.api.schemas.investigation_results_response import (
    EvidenceResult,
    HypothesisEvidenceResult,
    HypothesisResult,
    InvestigationResultDetails,
    InvestigationResultsResponse,
)
from aioa.api.schemas.investigation_status_response import InvestigationStatusResponse
from aioa.application.commands.create_investigation import CreateInvestigationCommand
from aioa.application.services.investigation_service import InvestigationService

router = APIRouter(prefix="/investigations", tags=["Investigations"])


# this route creates the initial investigation request
# and initiates backround job to start the actual investigation process
@router.post(
    "",
    response_model=InvestigationAcknowledgement,
    status_code=status.HTTP_201_CREATED,
)
def create_investigation(
    investigation_request: CreateInvestigationCommand,
    background_tasks: BackgroundTasks,
    request: Request,
) -> InvestigationAcknowledgement:

    # persist the initial investigation to db before ack
    persisted_investigation = InvestigationService().create_investigation(investigation_request)

    # create a background job which will actually start the investigation execution
    # fast api registers the investigation_execution_service as background task
    background_tasks.add_task(
        request.app.state.investigation_execution_service.execute_investigation,
        persisted_investigation.investigation_id,
    )

    # respond with initial ack to user on successful investigation creation
    acknowledgement = InvestigationAcknowledgement(
        created_at=persisted_investigation.created_at,
        status=persisted_investigation.status,
        investigation_id=persisted_investigation.investigation_id,
        display_id=persisted_investigation.display_id,
        thread_id=persisted_investigation.thread_id,
    )
    return acknowledgement


# this route fetches the latest investigation status from persistance
@router.get(
    "/{investigation_id}/status",
    response_model=InvestigationStatusResponse,
)
def get_investigation_status(
    investigation_id: UUID,
) -> InvestigationStatusResponse:

    investigation = InvestigationService().get_investigation(
        investigation_id=investigation_id,
    )

    if investigation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Investigation not found: {investigation_id}",
        )

    return InvestigationStatusResponse(
        investigation_id=investigation.investigation_id,
        display_id=investigation.display_id,
        status=investigation.status,
        created_at=investigation.created_at,
        started_at=investigation.started_at,
        finished_at=investigation.finished_at,
        updated_at=investigation.updated_at,
        last_failure_reason=investigation.last_failure_reason,
    )


# this api fetched the complete investigation result for current investigation
@router.get(
    "/{investigation_id}/results",
    response_model=InvestigationResultsResponse,
)
def get_investigation_results(
    investigation_id: UUID,
) -> InvestigationResultsResponse:

    results = InvestigationService().get_investigation_results(
        investigation_id=investigation_id,
    )

    if results is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Investigation not found: {investigation_id}",
        )

    investigation, hypotheses, evidence, evidence_links = results

    return InvestigationResultsResponse(
        investigation=InvestigationResultDetails(
            investigation_id=investigation.investigation_id,
            display_id=investigation.display_id,
            incident_description=investigation.incident_context["description"],
            reference_id=investigation.incident_context.get("reference_id"),
            status=investigation.status,
            outcome=investigation.outcome,
            final_findings=investigation.final_findings,
            created_at=investigation.created_at,
            started_at=investigation.started_at,
            finished_at=investigation.finished_at,
            updated_at=investigation.updated_at,
        ),
        hypotheses=[HypothesisResult(**hypothesis.model_dump()) for hypothesis in hypotheses],
        evidence=[
            EvidenceResult(**record.model_dump(exclude={"tool_execution_id"}))
            for record in evidence
        ],
        hypothesis_evidence_links=[
            HypothesisEvidenceResult(**link.model_dump()) for link in evidence_links
        ],
    )


# retrieves historical investigations with pagination
@router.get(
    "",
    response_model=InvestigationListResponse,
)
def list_investigations(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> InvestigationListResponse:

    investigations, total = InvestigationService().list_investigations(
        page=page,
        page_size=page_size,
    )

    items = [
        InvestigationListItem(
            investigation_id=investigation.investigation_id,
            display_id=investigation.display_id,
            incident_description=investigation.incident_context["description"],
            reference_id=investigation.incident_context.get("reference_id"),
            source_application=investigation.incident_context.get("source_application"),
            status=investigation.status,
            outcome=investigation.outcome,
            created_at=investigation.created_at,
            updated_at=investigation.updated_at,
            finished_at=investigation.finished_at,
        )
        for investigation in investigations
    ]

    total_pages = (total + page_size - 1) // page_size

    return InvestigationListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )
