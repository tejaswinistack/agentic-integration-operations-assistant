from fastapi import APIRouter, BackgroundTasks, Request, status

from aioa.api.schemas.investigation_acknowledgement import InvestigationAcknowledgement
from aioa.application.commands.create_investigation import CreateInvestigationCommand
from aioa.application.services.investigation_service import InvestigationService

router = APIRouter(prefix="/investigations", tags=["Investigations"])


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
