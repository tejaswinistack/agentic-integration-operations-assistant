from datetime import UTC, datetime
from uuid import UUID, uuid4

from aioa.application.commands.create_investigation import CreateInvestigationCommand
from aioa.config.settings import get_settings
from aioa.domain.incident import IncidentContext
from aioa.domain.investigation import Investigation
from aioa.persistence.database import get_session_factory
from aioa.persistence.repositories.investigation_repository import InvestigationRepository


class InvestigationService:
    def __init__(self) -> None:

        # get config value
        self._settings = get_settings()

        # fetch db session factory
        self._session_factory = get_session_factory()

    def create_investigation(self, request: CreateInvestigationCommand) -> Investigation:

        # define variables for Incident context
        incident_context: IncidentContext = {
            "title": None,
            "description": request.error_details,
            "source_application": request.source_application,
            "reference_id": request.reference_id,
            "api_name": request.api_name,
            "api_endpoint": request.api_endpoint,
            "environment": None,
            "affected_systems": [],
            "correlation_ids": [],
            "time_window_start": None,
            "time_window_end": None,
        }

        # define runtime unqui ids and timestamp fields
        current_time = datetime.now(UTC)
        current_date = current_time.strftime("%Y%m%d")

        created_at: datetime = current_time
        updated_at: datetime = current_time

        investigation_id: UUID = uuid4()
        thread_id: str = str(uuid4())
        display_id: str = f"AIOA-{current_date}-{investigation_id.hex[:12].upper()}"

        # define the Investigation pydantic entities
        investigation: Investigation = Investigation(
            investigation_id=investigation_id,
            thread_id=thread_id,
            display_id=display_id,
            created_at=created_at,
            updated_at=updated_at,
            max_recovery_attempts=self._settings.max_recovery_attempts,
            incident_context=incident_context,
        )

        # persist the investigation object

        with self._session_factory.begin() as session:
            # create investigation repository instance
            repository = InvestigationRepository(session)

            # persist the investigation
            persisted_investigation = repository.create(investigation=investigation)

        return persisted_investigation

    # get existing investigation from persistance
    def get_investigation(self, investigation_id: UUID) -> Investigation | None:

        with self._session_factory.begin() as session:
            # create investigation repository instance
            repository = InvestigationRepository(session)

            # investigation retrived from persistance
            investigation = repository.get_by_id(investigation_id)

            return investigation
