import logging

from aioa.application.services.investigation_execution_service import (
    InvestigationExecutionService,
)
from aioa.application.services.investigation_service import InvestigationService
from aioa.domain.investigation import InvestigationStatus

logger = logging.getLogger(__name__)


#  coordinates recovery of interrupted investigations
class InvestigationRecoveryService:
    def __init__(
        self,
        investigation_service: InvestigationService,
        investigation_execution_service: InvestigationExecutionService,
    ) -> None:
        self._investigation_service = investigation_service
        self._investigation_execution_service = investigation_execution_service

    # recover investigations interrupted by an application shutdown
    def recover_interrupted_investigations(self) -> None:

        recovery_candidates = self._investigation_service.list_recovery_candidates()

        for investigation in recovery_candidates:
            try:
                # investigations which got interrupted before the investigation loop started
                if investigation.status == InvestigationStatus.CREATED:
                    self._investigation_execution_service.execute_investigation(
                        investigation_id=investigation.investigation_id
                    )

                # investigations interruped post investigation loop started
                elif investigation.status == InvestigationStatus.IN_PROGRESS:
                    has_checkpoint = self._investigation_execution_service.has_checkpoint(
                        thread_id=investigation.thread_id
                    )

                    # resume if checkpoint available
                    if has_checkpoint:
                        self._investigation_execution_service.resume_investigation(
                            investigation_id=investigation.investigation_id
                        )
                    # start new investigation if checkpoint not available
                    else:
                        self._investigation_execution_service.execute_investigation(
                            investigation_id=investigation.investigation_id
                        )

            # log execption for failed recovery attempt for current investigation id
            # proceed to next investigation
            except Exception:
                logger.exception(
                    "Failed to recover investigation %s",
                    investigation.investigation_id,
                )
                continue
