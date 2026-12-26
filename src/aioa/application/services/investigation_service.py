from datetime import UTC, datetime
from uuid import UUID, uuid4

from aioa.application.commands.create_investigation import CreateInvestigationCommand
from aioa.config.settings import get_settings
from aioa.domain.evidence import EvidenceRecord
from aioa.domain.hypothesis import Hypothesis, HypothesisEvidenceLink
from aioa.domain.incident import IncidentContext
from aioa.domain.investigation import Investigation, InvestigationStatus
from aioa.persistence.database import get_session_factory
from aioa.persistence.repositories.evidence_repository import EvidenceRepository
from aioa.persistence.repositories.hypothesis_repository import HypothesisRepository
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

    # update investigation status to db
    def update_investigation_status(
        self,
        investigation_id: UUID,
        status: InvestigationStatus,
        failure_reason: str | None = None,
    ) -> Investigation | None:

        with self._session_factory.begin() as session:
            repository = InvestigationRepository(session)

            # retrieve the existing investigation
            investigation = repository.get_by_id(investigation_id)

            if investigation is None:
                return None

            current_time = datetime.now(UTC)

            # build only the fields that need to change.
            # status and updated_at are getting changes as the call is received for update
            updates: dict[str, object] = {
                "status": status,
                "updated_at": current_time,
            }

            # check if investigation is started and needs update to started_at
            # records started_at update only for the first time
            if status == InvestigationStatus.IN_PROGRESS and investigation.started_at is None:
                updates["started_at"] = current_time

            # check if investigation failed, update finished_at and failure reason
            if status == InvestigationStatus.FAILED:
                updates["finished_at"] = current_time
                updates["last_failure_reason"] = failure_reason

            # check if investigation completed, update finished_at
            if status == InvestigationStatus.COMPLETED:
                updates["finished_at"] = current_time

            # update the investigation object with new updates field alone
            # keeping the existing feields as is
            updated_investigation = investigation.model_copy(update=updates)

            # update the details in persistance layer
            persisted_investigation = repository.update(investigation=updated_investigation)

            return persisted_investigation

    # get complete investigation result
    # Investigation details/lifecycle | evidence | hypothesis | outcome
    def get_investigation_results(
        self,
        investigation_id: UUID,
    ) -> (
        tuple[
            Investigation,
            list[Hypothesis],
            list[EvidenceRecord],
            list[HypothesisEvidenceLink],
        ]
        | None
    ):

        with self._session_factory.begin() as session:
            # 1. Investigation details
            investigation_repository = InvestigationRepository(session)

            # retrieve the existing investigation
            investigation = investigation_repository.get_by_id(investigation_id)

            if investigation is None:
                return None

            # 2. hypothesis details
            hypotheses_repository = HypothesisRepository(session)

            # retrive hypotheses corresponding to current investigation
            hypotheses = hypotheses_repository.list_by_investigation_id(investigation_id)

            # 3. evidence details
            evidence_repository = EvidenceRepository(session)

            # retrive evidences corresponding to current investigation
            evidences = evidence_repository.list_by_investigation_id(investigation_id)

            # 4. evidence hypothesis links

            evidence_links: list[HypothesisEvidenceLink] = []

            for hypothesis in hypotheses:
                evidence_links.extend(
                    hypotheses_repository.list_evidence_links(hypothesis.hypothesis_id)
                )

        return (
            investigation,
            hypotheses,
            evidences,
            evidence_links,
        )
