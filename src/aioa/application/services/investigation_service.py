from datetime import UTC, datetime
from uuid import UUID, uuid4

from aioa.application.commands.create_investigation import CreateInvestigationCommand
from aioa.config.settings import get_settings
from aioa.domain.evidence import EvidenceRecord
from aioa.domain.hypothesis import (
    Hypothesis,
    HypothesisAssessment,
    HypothesisConfidence,
    HypothesisEvidenceLink,
    HypothesisStatus,
)
from aioa.domain.incident import IncidentContext
from aioa.domain.investigation import Investigation, InvestigationOutcome, InvestigationStatus
from aioa.llm.reasoning.model_output_schema import InvestigationDecision, InvestigationResponse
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
            "description": request.error_details,
            "source_application": request.source_application,
            "reference_id": request.reference_id,
            "api_name": request.api_name,
            "api_endpoint": request.api_endpoint,
            "affected_systems": [],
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
        final_findings: str | None = None,
        outcome: InvestigationOutcome | None = None,
    ) -> Investigation | None:

        with self._session_factory.begin() as session:
            repository = InvestigationRepository(session)

            # retrieve the existing investigation
            investigation = repository.get_by_id(investigation_id)

            if investigation is None:
                return None

            if investigation.status in {
                InvestigationStatus.COMPLETED,
                InvestigationStatus.FAILED,
                InvestigationStatus.CANCELLED,
            }:
                raise ValueError(
                    f"Cannot update investigation {investigation_id}: "
                    f"investigation is already in terminal status "
                    f"{investigation.status.value}."
                )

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

            # check if investigation failed/completed/cancelled, update finished_at
            if status in {
                InvestigationStatus.COMPLETED,
                InvestigationStatus.FAILED,
                InvestigationStatus.CANCELLED,
            }:
                updates["finished_at"] = current_time

            if failure_reason is not None:
                updates["last_failure_reason"] = failure_reason

            if final_findings is not None:
                updates["final_findings"] = final_findings

            if outcome is not None:
                updates["outcome"] = outcome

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

    # get all historical investigations
    def list_investigations(
        self,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Investigation], int]:

        with self._session_factory.begin() as session:
            repository = InvestigationRepository(session)

            return repository.list_paginated(
                page=page,
                page_size=page_size,
            )

    # retrieve investigations eligible for startup recovery
    def list_recovery_candidates(self) -> list[Investigation]:

        with self._session_factory() as session:
            repository = InvestigationRepository(session)
            return repository.list_recovery_candidates()

    # record a recovery attempt for an eligible investigation.
    def record_recovery_attempt(
        self,
        investigation_id: UUID,
    ) -> Investigation | None:

        with self._session_factory.begin() as session:
            repository = InvestigationRepository(session)

            investigation = repository.get_by_id(investigation_id)

            if investigation is None:
                return None

            if investigation.status not in {
                InvestigationStatus.CREATED,
                InvestigationStatus.IN_PROGRESS,
            }:
                return None

            if investigation.recovery_attempt_count >= investigation.max_recovery_attempts:
                return None

            current_time = datetime.now(UTC)

            updated_investigation = investigation.model_copy(
                update={
                    "recovery_attempt_count": investigation.recovery_attempt_count + 1,
                    "last_recovery_at": current_time,
                    "updated_at": current_time,
                }
            )

            return repository.update(updated_investigation)

    # this service gets the investigation response from llm
    # vakidates and updates the hypothesis and evidence-hypothesis associations,
    # current investigation gaps and final investigation findings and outcome
    def process_investigation_findings(
        self,
        investigation_id: UUID,
        response: InvestigationResponse,
    ) -> tuple[list[Hypothesis], list[HypothesisEvidenceLink]]:

        # keep transaction boundry across all repo updates
        with self._session_factory.begin() as session:
            investigation_repository = InvestigationRepository(session)
            hypothesis_repository = HypothesisRepository(session)
            evidence_repository = EvidenceRepository(session)

            # verify if valid investigation id available in persistance
            investigation = investigation_repository.get_by_id(investigation_id)
            if investigation is None:
                raise ValueError(f"Investigation not found: {investigation_id}")

            ### 1. New hypothesis validation and update

            # verify if new hypothesis refs by llm are unique
            new_hypothesis_refs = [
                hypothesis.hypothesis_ref for hypothesis in response.new_hypotheses
            ]

            if len(new_hypothesis_refs) != len(set(new_hypothesis_refs)):
                raise ValueError("Duplicate hypothesis references in model response.")

            # for application level refernec maintenance
            hypothesis_ref_map: dict[str, UUID] = {}

            # define new hypothesis object to insert to db
            for new_hypothesis in response.new_hypotheses:
                hypothesis_id = uuid4()
                current_time = datetime.now(UTC)

                hypothesis = Hypothesis(
                    hypothesis_id=hypothesis_id,
                    investigation_id=investigation_id,
                    description=new_hypothesis.description,
                    rationale=new_hypothesis.rationale,
                    status=new_hypothesis.status or HypothesisStatus.ACTIVE,
                    assessment=(new_hypothesis.assessment or HypothesisAssessment.UNASSESSED),
                    confidence=(new_hypothesis.confidence or HypothesisConfidence.UNKNOWN),
                    created_at=current_time,
                    updated_at=current_time,
                )

                # persist the new hypothesis yo hypothesis table
                hypothesis_repository.create(hypothesis)

                # maintain the llm provided hypothesis ref to app genered hypothesis id mapping
                hypothesis_ref_map[new_hypothesis.hypothesis_ref] = hypothesis_id

            ### 2. Existing hypothesis validation and update

            # verify if existing hypothesis ids from llm are unique
            update_ids = [item.hypothesis_id for item in response.hypothesis_updates]

            if len(update_ids) != len(set(update_ids)):
                raise ValueError("Duplicate hypothesis updates in model response.")

            # 2.1 Validate if all hypothesis exist in db before persisting
            existing_hypotheses: dict[UUID, Hypothesis] = {}

            # fetch the existing hypothesis id and verify if exists and
            # belongs to current investigation
            for hypothesis_update in response.hypothesis_updates:
                existing_hypothesis = hypothesis_repository.get_by_id(
                    hypothesis_update.hypothesis_id
                )

                if existing_hypothesis is None:
                    raise ValueError(f"Hypothesis not found: {hypothesis_update.hypothesis_id}")

                if existing_hypothesis.investigation_id != investigation_id:
                    raise ValueError(
                        f"Hypothesis does not belong to investigation: "
                        f"{hypothesis_update.hypothesis_id}"
                    )

                # store the db fetched in existing_hypotheses
                # this will be used as the base object when applying LLM updates.
                existing_hypotheses[existing_hypothesis.hypothesis_id] = existing_hypothesis

            # 2.2 Update all hypothesis to db with eixsting hypothesis+llm delta
            for hypothesis_update in response.hypothesis_updates:
                # get existing hypothesis
                existing_hypothesis = existing_hypotheses[hypothesis_update.hypothesis_id]

                # with llm delta
                updated_hypothesis = Hypothesis.model_validate(
                    {
                        **existing_hypothesis.model_dump(),
                        "rationale": (
                            hypothesis_update.rationale
                            if hypothesis_update.rationale is not None
                            else existing_hypothesis.rationale
                        ),
                        "status": (
                            hypothesis_update.status
                            if hypothesis_update.status is not None
                            else existing_hypothesis.status
                        ),
                        "assessment": (
                            hypothesis_update.assessment
                            if hypothesis_update.assessment is not None
                            else existing_hypothesis.assessment
                        ),
                        "confidence": (
                            hypothesis_update.confidence
                            if hypothesis_update.confidence is not None
                            else existing_hypothesis.confidence
                        ),
                        "updated_at": datetime.now(UTC),
                    }
                )

                # update to db
                persisted_hypothesis = hypothesis_repository.update(updated_hypothesis)

                if persisted_hypothesis is None:
                    raise ValueError(
                        f"Unable to update hypothesis: {updated_hypothesis.hypothesis_id}"
                    )

            # 3. establish evidence hypothesis link is valid and persist

            # fecth existing hypothesis-evidence links from db for current investigation
            existing_links: dict[
                tuple[UUID, UUID],
                HypothesisEvidenceLink,
            ] = {
                (link.hypothesis_id, link.evidence_id): link
                for link in hypothesis_repository.list_evidence_pairs_by_investigation(
                    investigation_id
                )
            }

            # track unique evidence-hypothesis associations from the current LLM response.
            validated_links: dict[
                tuple[UUID, UUID],
                HypothesisEvidenceLink,
            ] = {}

            for link in response.hypothesis_evidence_links:
                # EVIDENCE CHECKS

                # validate if llm provided evidence in link is available
                # and part of current investigation
                evidence = evidence_repository.get_by_id(link.evidence_id)

                if evidence is None:
                    raise ValueError(f"Evidence not found: {link.evidence_id}")

                if evidence.investigation_id != investigation_id:
                    raise ValueError(
                        f"Evidence does not belong to investigation: {link.evidence_id}"
                    )

                # HYPOTHESIS CHECKS

                # validate if llm provided evidence link corresponds to existing hypothesis
                if link.hypothesis_id is not None:
                    linked_hypothesis = hypothesis_repository.get_by_id(link.hypothesis_id)

                    if linked_hypothesis is None:
                        raise ValueError(f"Hypothesis not found: {link.hypothesis_id}")

                    if linked_hypothesis.investigation_id != investigation_id:
                        raise ValueError(
                            f"Hypothesis does not belong to investigation: {link.hypothesis_id}"
                        )

                # validate if llm provided evidence link corresponds to new hypotheses_ref
                else:
                    hypothesis_ref = link.hypothesis_ref

                    if hypothesis_ref is None or hypothesis_ref not in hypothesis_ref_map:
                        raise ValueError(f"Unknown new hypothesis reference: {hypothesis_ref}")

                # assign id if existing hypothesis, else fetch new id created for new hypothesis ref
                if link.hypothesis_id is not None:
                    hypothesis_id = link.hypothesis_id
                else:
                    hypothesis_ref = link.hypothesis_ref

                    if hypothesis_ref is None:
                        raise ValueError("Hypothesis reference is required for new hypotheses.")

                    hypothesis_id = hypothesis_ref_map[hypothesis_ref]

                # llm provided evidence link
                link_pair = (hypothesis_id, link.evidence_id)

                # CREATE DB OBJECT: for new link to be inserted to db
                evidence_link = HypothesisEvidenceLink(
                    hypothesis_id=hypothesis_id,
                    evidence_id=link.evidence_id,
                    role=link.role,
                    rationale=link.rationale,
                )

                # HYPOTHESIS-EVIDENCE LINK CHECKS - checks before db insert

                # 1. check for duplicate links within the current LLM response.
                existing_response_link = validated_links.get(link_pair)

                if existing_response_link is not None:
                    # Compare against the normalized incoming domain object.
                    if (
                        existing_response_link.role != evidence_link.role
                        or existing_response_link.rationale != evidence_link.rationale
                    ):
                        raise ValueError(
                            "Conflicting evidence-hypothesis associations in model response "
                            f"for hypothesis {hypothesis_id} and evidence {link.evidence_id}."
                        )

                    # Identical duplicate: ignore the repeated association.
                    continue

                # updating validated_links(llm response) with new entry
                validated_links[link_pair] = evidence_link

                # 2. validate if current evidence link is already in db
                # for current investigation
                existing_link = existing_links.get(link_pair)

                # new link found, insert to db
                if existing_link is None:
                    hypothesis_repository.link_evidence(evidence_link)
                    existing_links[link_pair] = evidence_link
                    continue

                # existing link in db but different role or rational, update db
                if (
                    existing_link.role != evidence_link.role
                    or existing_link.rationale != evidence_link.rationale
                ):
                    hypothesis_repository.update_evidence_link(evidence_link)
                    existing_links[link_pair] = evidence_link

            # 4. for final investigation findings and outcome
            if response.decision == InvestigationDecision.COMPLETE:
                updated_investigation = investigation.model_copy(
                    update={
                        "final_findings": response.final_findings,
                        "outcome": response.investigation_outcome,
                    }
                )

                persisted_investigation = investigation_repository.update(updated_investigation)

                if persisted_investigation is None:
                    raise ValueError(f"Unable to update investigation: {investigation_id}")

            # 5. Retrieve the complete updated investigation state.
            updated_hypotheses = hypothesis_repository.list_by_investigation_id(investigation_id)

            updated_evidence_links: list[HypothesisEvidenceLink] = []

            for hypothesis in updated_hypotheses:
                updated_evidence_links.extend(
                    hypothesis_repository.list_evidence_links(hypothesis.hypothesis_id)
                )

        return updated_hypotheses, updated_evidence_links
