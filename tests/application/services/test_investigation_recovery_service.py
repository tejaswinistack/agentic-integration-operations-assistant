from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from aioa.application.services.investigation_recovery_service import (
    InvestigationRecoveryService,
)
from aioa.domain.investigation import (
    InvestigationOutcome,
    InvestigationStatus,
)


def make_investigation(
    status: InvestigationStatus,
    recovery_attempt_count: int = 0,
    max_recovery_attempts: int = 3,
) -> SimpleNamespace:
    return SimpleNamespace(
        investigation_id=uuid4(),
        thread_id=str(uuid4()),
        status=status,
        recovery_attempt_count=recovery_attempt_count,
        max_recovery_attempts=max_recovery_attempts,
    )


@pytest.fixture
def investigation_service() -> MagicMock:
    return MagicMock()


@pytest.fixture
def execution_service() -> MagicMock:
    return MagicMock()


@pytest.fixture
def recovery_service(
    investigation_service: MagicMock,
    execution_service: MagicMock,
) -> InvestigationRecoveryService:
    return InvestigationRecoveryService(
        investigation_service=investigation_service,
        investigation_execution_service=execution_service,
    )


def test_created_investigation_is_executed_fresh(
    recovery_service: InvestigationRecoveryService,
    investigation_service: MagicMock,
    execution_service: MagicMock,
) -> None:
    investigation = make_investigation(InvestigationStatus.CREATED)

    investigation_service.list_recovery_candidates.return_value = [investigation]
    investigation_service.record_recovery_attempt.return_value = investigation

    recovery_service.recover_interrupted_investigations()

    investigation_service.record_recovery_attempt.assert_called_once_with(
        investigation_id=investigation.investigation_id
    )
    execution_service.execute_investigation.assert_called_once_with(
        investigation_id=investigation.investigation_id
    )
    execution_service.has_checkpoint.assert_not_called()
    execution_service.resume_investigation.assert_not_called()


def test_in_progress_investigation_with_checkpoint_is_resumed(
    recovery_service: InvestigationRecoveryService,
    investigation_service: MagicMock,
    execution_service: MagicMock,
) -> None:
    investigation = make_investigation(InvestigationStatus.IN_PROGRESS)

    investigation_service.list_recovery_candidates.return_value = [investigation]
    investigation_service.record_recovery_attempt.return_value = investigation
    execution_service.has_checkpoint.return_value = True

    recovery_service.recover_interrupted_investigations()

    investigation_service.record_recovery_attempt.assert_called_once_with(
        investigation_id=investigation.investigation_id
    )
    execution_service.has_checkpoint.assert_called_once_with(thread_id=investigation.thread_id)
    execution_service.resume_investigation.assert_called_once_with(
        investigation_id=investigation.investigation_id
    )
    execution_service.execute_investigation.assert_not_called()


def test_in_progress_investigation_without_checkpoint_starts_fresh(
    recovery_service: InvestigationRecoveryService,
    investigation_service: MagicMock,
    execution_service: MagicMock,
) -> None:
    investigation = make_investigation(InvestigationStatus.IN_PROGRESS)

    investigation_service.list_recovery_candidates.return_value = [investigation]
    investigation_service.record_recovery_attempt.return_value = investigation
    execution_service.has_checkpoint.return_value = False

    recovery_service.recover_interrupted_investigations()

    execution_service.has_checkpoint.assert_called_once_with(thread_id=investigation.thread_id)
    execution_service.execute_investigation.assert_called_once_with(
        investigation_id=investigation.investigation_id
    )
    execution_service.resume_investigation.assert_not_called()


def test_candidate_is_skipped_when_recovery_attempt_cannot_be_recorded(
    recovery_service: InvestigationRecoveryService,
    investigation_service: MagicMock,
    execution_service: MagicMock,
) -> None:
    investigation = make_investigation(InvestigationStatus.CREATED)

    investigation_service.list_recovery_candidates.return_value = [investigation]
    investigation_service.record_recovery_attempt.return_value = None

    recovery_service.recover_interrupted_investigations()

    execution_service.execute_investigation.assert_not_called()
    execution_service.has_checkpoint.assert_not_called()
    execution_service.resume_investigation.assert_not_called()


def test_failed_recovery_with_attempts_remaining_does_not_mark_failed(
    recovery_service: InvestigationRecoveryService,
    investigation_service: MagicMock,
    execution_service: MagicMock,
) -> None:
    investigation = make_investigation(
        status=InvestigationStatus.IN_PROGRESS,
        recovery_attempt_count=1,
        max_recovery_attempts=3,
    )

    updated_investigation = make_investigation(
        status=InvestigationStatus.IN_PROGRESS,
        recovery_attempt_count=2,
        max_recovery_attempts=3,
    )
    updated_investigation.investigation_id = investigation.investigation_id

    investigation_service.list_recovery_candidates.return_value = [investigation]
    investigation_service.record_recovery_attempt.return_value = updated_investigation

    execution_service.has_checkpoint.side_effect = RuntimeError(
        "Checkpoint store temporarily unavailable"
    )

    investigation_service.get_investigation.return_value = updated_investigation

    recovery_service.recover_interrupted_investigations()

    investigation_service.get_investigation.assert_called_once_with(
        investigation_id=investigation.investigation_id
    )
    investigation_service.update_investigation_status.assert_not_called()


def test_failed_final_recovery_attempt_marks_investigation_failed(
    recovery_service: InvestigationRecoveryService,
    investigation_service: MagicMock,
    execution_service: MagicMock,
) -> None:
    investigation = make_investigation(
        status=InvestigationStatus.CREATED,
        recovery_attempt_count=2,
        max_recovery_attempts=3,
    )

    updated_investigation = make_investigation(
        status=InvestigationStatus.CREATED,
        recovery_attempt_count=3,
        max_recovery_attempts=3,
    )
    updated_investigation.investigation_id = investigation.investigation_id

    investigation_service.list_recovery_candidates.return_value = [investigation]
    investigation_service.record_recovery_attempt.return_value = updated_investigation

    execution_service.execute_investigation.side_effect = RuntimeError(
        "Execution could not be started"
    )

    investigation_service.get_investigation.return_value = updated_investigation

    recovery_service.recover_interrupted_investigations()

    investigation_service.update_investigation_status.assert_called_once_with(
        investigation_id=investigation.investigation_id,
        status=InvestigationStatus.FAILED,
        failure_reason="Maximum recovery attempts exhausted.",
        final_findings=(
            "The investigation could not be recovered within the "
            "configured maximum recovery attempts."
        ),
        outcome=InvestigationOutcome.INCONCLUSIVE,
    )


def test_already_failed_investigation_is_not_updated_again(
    recovery_service: InvestigationRecoveryService,
    investigation_service: MagicMock,
    execution_service: MagicMock,
) -> None:
    investigation = make_investigation(
        status=InvestigationStatus.IN_PROGRESS,
        recovery_attempt_count=2,
        max_recovery_attempts=3,
    )

    updated_investigation = make_investigation(
        status=InvestigationStatus.IN_PROGRESS,
        recovery_attempt_count=3,
        max_recovery_attempts=3,
    )
    updated_investigation.investigation_id = investigation.investigation_id

    failed_investigation = make_investigation(
        status=InvestigationStatus.FAILED,
        recovery_attempt_count=3,
        max_recovery_attempts=3,
    )
    failed_investigation.investigation_id = investigation.investigation_id

    investigation_service.list_recovery_candidates.return_value = [investigation]
    investigation_service.record_recovery_attempt.return_value = updated_investigation

    execution_service.has_checkpoint.side_effect = RuntimeError("Checkpoint lookup failed")

    investigation_service.get_investigation.return_value = failed_investigation

    recovery_service.recover_interrupted_investigations()

    investigation_service.update_investigation_status.assert_not_called()


def test_successful_recovery_does_not_mark_investigation_failed(
    recovery_service: InvestigationRecoveryService,
    investigation_service: MagicMock,
    execution_service: MagicMock,
) -> None:
    investigation = make_investigation(InvestigationStatus.IN_PROGRESS)

    investigation_service.list_recovery_candidates.return_value = [investigation]
    investigation_service.record_recovery_attempt.return_value = investigation
    execution_service.has_checkpoint.return_value = True

    recovery_service.recover_interrupted_investigations()

    execution_service.resume_investigation.assert_called_once_with(
        investigation_id=investigation.investigation_id
    )
    investigation_service.get_investigation.assert_not_called()
    investigation_service.update_investigation_status.assert_not_called()


def test_failure_of_one_candidate_does_not_prevent_next_candidate_recovery(
    recovery_service: InvestigationRecoveryService,
    investigation_service: MagicMock,
    execution_service: MagicMock,
) -> None:
    first_investigation = make_investigation(
        status=InvestigationStatus.CREATED,
        recovery_attempt_count=0,
        max_recovery_attempts=3,
    )
    second_investigation = make_investigation(
        status=InvestigationStatus.CREATED,
        recovery_attempt_count=0,
        max_recovery_attempts=3,
    )

    first_updated = make_investigation(
        status=InvestigationStatus.CREATED,
        recovery_attempt_count=1,
        max_recovery_attempts=3,
    )
    first_updated.investigation_id = first_investigation.investigation_id

    second_updated = make_investigation(
        status=InvestigationStatus.CREATED,
        recovery_attempt_count=1,
        max_recovery_attempts=3,
    )
    second_updated.investigation_id = second_investigation.investigation_id

    investigation_service.list_recovery_candidates.return_value = [
        first_investigation,
        second_investigation,
    ]
    investigation_service.record_recovery_attempt.side_effect = [
        first_updated,
        second_updated,
    ]

    execution_service.execute_investigation.side_effect = [
        RuntimeError("First investigation failed"),
        None,
    ]

    investigation_service.get_investigation.return_value = first_updated

    recovery_service.recover_interrupted_investigations()

    assert investigation_service.record_recovery_attempt.call_count == 2
    assert execution_service.execute_investigation.call_count == 2

    execution_service.execute_investigation.assert_any_call(
        investigation_id=first_investigation.investigation_id
    )
    execution_service.execute_investigation.assert_any_call(
        investigation_id=second_investigation.investigation_id
    )
