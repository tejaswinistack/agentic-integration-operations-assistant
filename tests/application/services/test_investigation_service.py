from collections.abc import Iterator
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from aioa.application.commands.create_investigation import CreateInvestigationCommand
from aioa.application.services import investigation_service as service_module
from aioa.application.services.investigation_service import InvestigationService
from aioa.domain.evidence import EvidenceRecord
from aioa.domain.hypothesis import Hypothesis, HypothesisEvidenceRole
from aioa.domain.investigation import Investigation, InvestigationStatus
from aioa.llm.reasoning.model_output_schema import (
    HypothesisEvidenceAssessment,
    InvestigationDecision,
    InvestigationResponse,
    NewHypothesis,
)
from aioa.persistence.models import Base
from aioa.persistence.repositories.evidence_repository import EvidenceRepository


@pytest.fixture
def investigation_service(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[InvestigationService]:
    # Use an isolated in-memory SQLite database for every test.
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(bind=engine)

    test_session_factory = sessionmaker(bind=engine)

    # Replace application configuration and database dependencies.
    monkeypatch.setattr(
        service_module,
        "get_session_factory",
        lambda: test_session_factory,
    )
    monkeypatch.setattr(
        service_module,
        "get_settings",
        lambda: SimpleNamespace(max_recovery_attempts=3),
    )

    service = InvestigationService()

    yield service

    engine.dispose()


@pytest.fixture
def created_investigation(
    investigation_service: InvestigationService,
) -> Investigation:
    command = CreateInvestigationCommand(
        error_details="Orders API returning HTTP 504",
        source_application="Order Management",
        reference_id="ORD-TEST-1001",
        api_name="Orders API",
        api_endpoint="/api/orders",
    )

    return investigation_service.create_investigation(command)


@pytest.fixture
def hypothesis_and_evidence(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
) -> tuple[Hypothesis, EvidenceRecord]:
    """Create one persisted hypothesis and one evidence record."""

    hypothesis_ref = "new_hypothesis_1"

    response = InvestigationResponse(
        decision=InvestigationDecision.CONTINUE_ASSESSMENT,
        rationale="Initial hypothesis for association tests.",
        new_hypotheses=[
            NewHypothesis(
                hypothesis_ref=hypothesis_ref,
                description="Database connection pool exhaustion",
                rationale="The API may be waiting for database connections.",
            )
        ],
    )

    investigation_service.process_investigation_findings(
        created_investigation.investigation_id,
        response,
    )

    # Retrieve the newly persisted hypothesis.
    results = investigation_service.get_investigation_results(
        created_investigation.investigation_id
    )

    assert results is not None
    _, hypotheses, _, _ = results
    assert len(hypotheses) == 1

    hypothesis = hypotheses[0]

    evidence = EvidenceRecord(
        evidence_id=uuid4(),
        investigation_id=created_investigation.investigation_id,
        tool_execution_id=uuid4(),
        source="monitoring",
        payload={"active_connections": 100},
    )

    with investigation_service._session_factory.begin() as session:
        EvidenceRepository(session).create(evidence)

    return hypothesis, evidence


def test_create_investigation_persists_updated_incident_context(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
) -> None:
    retrieved = investigation_service.get_investigation(created_investigation.investigation_id)

    assert retrieved is not None
    assert retrieved.incident_context == {
        "description": "Orders API returning HTTP 504",
        "source_application": "Order Management",
        "reference_id": "ORD-TEST-1001",
        "api_name": "Orders API",
        "api_endpoint": "/api/orders",
        "affected_systems": [],
    }


def test_update_investigation_to_in_progress(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
) -> None:
    updated = investigation_service.update_investigation_status(
        investigation_id=created_investigation.investigation_id,
        status=InvestigationStatus.IN_PROGRESS,
    )

    assert updated is not None
    assert updated.status == InvestigationStatus.IN_PROGRESS
    assert updated.started_at is not None
    assert updated.finished_at is None
    assert updated.updated_at > created_investigation.updated_at


def test_in_progress_does_not_overwrite_existing_started_at(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
) -> None:
    first_update = investigation_service.update_investigation_status(
        investigation_id=created_investigation.investigation_id,
        status=InvestigationStatus.IN_PROGRESS,
    )

    assert first_update is not None
    original_started_at = first_update.started_at

    second_update = investigation_service.update_investigation_status(
        investigation_id=created_investigation.investigation_id,
        status=InvestigationStatus.IN_PROGRESS,
    )

    assert second_update is not None
    assert second_update.started_at == original_started_at


def test_update_investigation_to_completed(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
) -> None:
    updated = investigation_service.update_investigation_status(
        investigation_id=created_investigation.investigation_id,
        status=InvestigationStatus.COMPLETED,
    )

    assert updated is not None
    assert updated.status == InvestigationStatus.COMPLETED
    assert updated.finished_at is not None
    assert updated.updated_at > created_investigation.updated_at


def test_update_investigation_to_failed(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
) -> None:
    failure_reason = "Monitoring service unavailable"

    updated = investigation_service.update_investigation_status(
        investigation_id=created_investigation.investigation_id,
        status=InvestigationStatus.FAILED,
        failure_reason=failure_reason,
    )

    assert updated is not None
    assert updated.status == InvestigationStatus.FAILED
    assert updated.finished_at is not None
    assert updated.last_failure_reason == failure_reason


@pytest.mark.parametrize(
    "terminal_status",
    [
        InvestigationStatus.COMPLETED,
        InvestigationStatus.FAILED,
        InvestigationStatus.CANCELLED,
    ],
)
def test_terminal_investigation_cannot_be_updated(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
    terminal_status: InvestigationStatus,
) -> None:
    terminal = investigation_service.update_investigation_status(
        investigation_id=created_investigation.investigation_id,
        status=terminal_status,
    )

    assert terminal is not None
    assert terminal.status == terminal_status
    assert terminal.finished_at is not None

    with pytest.raises(ValueError, match="already in terminal status"):
        investigation_service.update_investigation_status(
            investigation_id=created_investigation.investigation_id,
            status=InvestigationStatus.IN_PROGRESS,
        )

    retrieved = investigation_service.get_investigation(created_investigation.investigation_id)

    assert retrieved is not None
    assert retrieved.status == terminal_status
    assert retrieved.finished_at == terminal.finished_at


def test_update_preserves_unrelated_investigation_fields(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
) -> None:
    updated = investigation_service.update_investigation_status(
        investigation_id=created_investigation.investigation_id,
        status=InvestigationStatus.IN_PROGRESS,
    )

    assert updated is not None
    assert updated.investigation_id == created_investigation.investigation_id
    assert updated.thread_id == created_investigation.thread_id
    assert updated.display_id == created_investigation.display_id
    assert updated.incident_context == created_investigation.incident_context
    assert updated.outcome == created_investigation.outcome
    assert updated.recovery_attempt_count == created_investigation.recovery_attempt_count
    assert updated.max_recovery_attempts == created_investigation.max_recovery_attempts
    assert updated.created_at == created_investigation.created_at


def test_update_nonexistent_investigation_returns_none(
    investigation_service: InvestigationService,
) -> None:
    updated = investigation_service.update_investigation_status(
        investigation_id=uuid4(),
        status=InvestigationStatus.IN_PROGRESS,
    )

    assert updated is None


def test_updated_at_is_persisted_to_database(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
) -> None:
    updated = investigation_service.update_investigation_status(
        investigation_id=created_investigation.investigation_id,
        status=InvestigationStatus.IN_PROGRESS,
    )

    assert updated is not None

    # Retrieve through a new database session.
    retrieved = investigation_service.get_investigation(created_investigation.investigation_id)

    assert retrieved is not None
    assert retrieved.updated_at == updated.updated_at
    assert retrieved.updated_at > created_investigation.updated_at


# ---------------------------------------------------------------------------
# FL-83: Duplicate evidence-hypothesis association validation
# ---------------------------------------------------------------------------


def test_identical_duplicate_evidence_links_are_deduplicated(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
    hypothesis_and_evidence: tuple[Hypothesis, EvidenceRecord],
) -> None:
    hypothesis, evidence = hypothesis_and_evidence

    link = HypothesisEvidenceAssessment(
        hypothesis_id=hypothesis.hypothesis_id,
        evidence_id=evidence.evidence_id,
        role=HypothesisEvidenceRole.SUPPORTING,
        rationale="The high connection count supports pool exhaustion.",
    )

    response = InvestigationResponse(
        decision=InvestigationDecision.CONTINUE_ASSESSMENT,
        rationale="Assess the evidence against the hypothesis.",
        hypothesis_evidence_links=[link, link.model_copy()],
    )

    investigation_service.process_investigation_findings(
        created_investigation.investigation_id,
        response,
    )

    results = investigation_service.get_investigation_results(
        created_investigation.investigation_id
    )

    assert results is not None
    _, _, _, evidence_links = results

    matching_links = [
        item
        for item in evidence_links
        if item.hypothesis_id == hypothesis.hypothesis_id
        and item.evidence_id == evidence.evidence_id
    ]

    assert len(matching_links) == 1
    assert matching_links[0].role == HypothesisEvidenceRole.SUPPORTING
    assert matching_links[0].rationale == ("The high connection count supports pool exhaustion.")


def test_conflicting_duplicate_roles_are_rejected_without_persisting_links(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
    hypothesis_and_evidence: tuple[Hypothesis, EvidenceRecord],
) -> None:
    hypothesis, evidence = hypothesis_and_evidence

    supporting_link = HypothesisEvidenceAssessment(
        hypothesis_id=hypothesis.hypothesis_id,
        evidence_id=evidence.evidence_id,
        role=HypothesisEvidenceRole.SUPPORTING,
        rationale="The high connection count supports pool exhaustion.",
    )

    contradicting_link = HypothesisEvidenceAssessment(
        hypothesis_id=hypothesis.hypothesis_id,
        evidence_id=evidence.evidence_id,
        role=HypothesisEvidenceRole.CONTRADICTING,
        rationale="The connection count does not indicate pool exhaustion.",
    )

    response = InvestigationResponse(
        decision=InvestigationDecision.CONTINUE_ASSESSMENT,
        rationale="The response contains conflicting evidence assessments.",
        hypothesis_evidence_links=[
            supporting_link,
            contradicting_link,
        ],
    )

    with pytest.raises(ValueError):
        investigation_service.process_investigation_findings(
            created_investigation.investigation_id,
            response,
        )

    results = investigation_service.get_investigation_results(
        created_investigation.investigation_id
    )

    assert results is not None
    _, _, _, evidence_links = results

    assert not any(
        item.hypothesis_id == hypothesis.hypothesis_id and item.evidence_id == evidence.evidence_id
        for item in evidence_links
    )


def test_conflicting_duplicate_rationales_are_rejected_without_persisting_links(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
    hypothesis_and_evidence: tuple[Hypothesis, EvidenceRecord],
) -> None:
    hypothesis, evidence = hypothesis_and_evidence

    first_link = HypothesisEvidenceAssessment(
        hypothesis_id=hypothesis.hypothesis_id,
        evidence_id=evidence.evidence_id,
        role=HypothesisEvidenceRole.SUPPORTING,
        rationale="The connection count is unusually high.",
    )

    second_link = HypothesisEvidenceAssessment(
        hypothesis_id=hypothesis.hypothesis_id,
        evidence_id=evidence.evidence_id,
        role=HypothesisEvidenceRole.SUPPORTING,
        rationale="The connection count indicates possible pool exhaustion.",
    )

    response = InvestigationResponse(
        decision=InvestigationDecision.CONTINUE_ASSESSMENT,
        rationale="The response contains conflicting evidence rationales.",
        hypothesis_evidence_links=[
            first_link,
            second_link,
        ],
    )

    with pytest.raises(ValueError):
        investigation_service.process_investigation_findings(
            created_investigation.investigation_id,
            response,
        )

    results = investigation_service.get_investigation_results(
        created_investigation.investigation_id
    )

    assert results is not None
    _, _, _, evidence_links = results

    assert not any(
        item.hypothesis_id == hypothesis.hypothesis_id and item.evidence_id == evidence.evidence_id
        for item in evidence_links
    )


def test_existing_evidence_link_is_not_inserted_again(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
    hypothesis_and_evidence: tuple[Hypothesis, EvidenceRecord],
) -> None:
    hypothesis, evidence = hypothesis_and_evidence

    link = HypothesisEvidenceAssessment(
        hypothesis_id=hypothesis.hypothesis_id,
        evidence_id=evidence.evidence_id,
        role=HypothesisEvidenceRole.SUPPORTING,
        rationale="The high connection count supports pool exhaustion.",
    )

    response = InvestigationResponse(
        decision=InvestigationDecision.CONTINUE_ASSESSMENT,
        rationale="Persist the association.",
        hypothesis_evidence_links=[link],
    )

    investigation_service.process_investigation_findings(
        created_investigation.investigation_id,
        response,
    )

    # Reprocess the same association.
    investigation_service.process_investigation_findings(
        created_investigation.investigation_id,
        response,
    )

    results = investigation_service.get_investigation_results(
        created_investigation.investigation_id
    )

    assert results is not None
    _, _, _, evidence_links = results

    matching_links = [
        item
        for item in evidence_links
        if item.hypothesis_id == hypothesis.hypothesis_id
        and item.evidence_id == evidence.evidence_id
    ]

    assert len(matching_links) == 1


def test_existing_evidence_link_duplicate_in_response_is_ignored(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
    hypothesis_and_evidence: tuple[Hypothesis, EvidenceRecord],
) -> None:
    hypothesis, evidence = hypothesis_and_evidence

    link = HypothesisEvidenceAssessment(
        hypothesis_id=hypothesis.hypothesis_id,
        evidence_id=evidence.evidence_id,
        role=HypothesisEvidenceRole.SUPPORTING,
        rationale="The high connection count supports pool exhaustion.",
    )

    # Persist the association first.
    investigation_service.process_investigation_findings(
        created_investigation.investigation_id,
        InvestigationResponse(
            decision=InvestigationDecision.CONTINUE_ASSESSMENT,
            rationale="Initial assessment.",
            hypothesis_evidence_links=[link],
        ),
    )

    # Repeat the already-persisted association within one response.
    investigation_service.process_investigation_findings(
        created_investigation.investigation_id,
        InvestigationResponse(
            decision=InvestigationDecision.CONTINUE_ASSESSMENT,
            rationale="Repeated assessment.",
            hypothesis_evidence_links=[link, link.model_copy()],
        ),
    )

    results = investigation_service.get_investigation_results(
        created_investigation.investigation_id
    )

    assert results is not None
    _, _, _, evidence_links = results

    matching_links = [
        item
        for item in evidence_links
        if item.hypothesis_id == hypothesis.hypothesis_id
        and item.evidence_id == evidence.evidence_id
    ]

    assert len(matching_links) == 1


def test_existing_evidence_link_conflict_in_response_is_rejected(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
    hypothesis_and_evidence: tuple[Hypothesis, EvidenceRecord],
) -> None:
    hypothesis, evidence = hypothesis_and_evidence

    existing_link = HypothesisEvidenceAssessment(
        hypothesis_id=hypothesis.hypothesis_id,
        evidence_id=evidence.evidence_id,
        role=HypothesisEvidenceRole.SUPPORTING,
        rationale="The high connection count supports pool exhaustion.",
    )

    # Persist the association first.
    investigation_service.process_investigation_findings(
        created_investigation.investigation_id,
        InvestigationResponse(
            decision=InvestigationDecision.CONTINUE_ASSESSMENT,
            rationale="Initial assessment.",
            hypothesis_evidence_links=[existing_link],
        ),
    )

    conflicting_link = existing_link.model_copy(
        update={
            "role": HypothesisEvidenceRole.CONTRADICTING,
        }
    )

    response = InvestigationResponse(
        decision=InvestigationDecision.CONTINUE_ASSESSMENT,
        rationale="Conflicting reassessment.",
        hypothesis_evidence_links=[
            existing_link,
            conflicting_link,
        ],
    )

    with pytest.raises(ValueError):
        investigation_service.process_investigation_findings(
            created_investigation.investigation_id,
            response,
        )

    results = investigation_service.get_investigation_results(
        created_investigation.investigation_id
    )

    assert results is not None
    _, _, _, evidence_links = results

    matching_links = [
        item
        for item in evidence_links
        if item.hypothesis_id == hypothesis.hypothesis_id
        and item.evidence_id == evidence.evidence_id
    ]

    assert len(matching_links) == 1
    assert matching_links[0].role == HypothesisEvidenceRole.SUPPORTING


def test_multiple_distinct_evidence_links_are_persisted(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
    hypothesis_and_evidence: tuple[Hypothesis, EvidenceRecord],
) -> None:
    hypothesis, evidence = hypothesis_and_evidence

    second_evidence = EvidenceRecord(
        evidence_id=uuid4(),
        investigation_id=created_investigation.investigation_id,
        tool_execution_id=uuid4(),
        source="monitoring",
        payload={"connection_wait_time_ms": 5000},
    )

    with investigation_service._session_factory.begin() as session:
        EvidenceRepository(session).create(second_evidence)

    links = [
        HypothesisEvidenceAssessment(
            hypothesis_id=hypothesis.hypothesis_id,
            evidence_id=evidence.evidence_id,
            role=HypothesisEvidenceRole.SUPPORTING,
            rationale="High active connection count.",
        ),
        HypothesisEvidenceAssessment(
            hypothesis_id=hypothesis.hypothesis_id,
            evidence_id=second_evidence.evidence_id,
            role=HypothesisEvidenceRole.SUPPORTING,
            rationale="High connection wait time.",
        ),
    ]

    response = InvestigationResponse(
        decision=InvestigationDecision.CONTINUE_ASSESSMENT,
        rationale="Assess multiple pieces of evidence.",
        hypothesis_evidence_links=links,
    )

    investigation_service.process_investigation_findings(
        created_investigation.investigation_id,
        response,
    )

    results = investigation_service.get_investigation_results(
        created_investigation.investigation_id
    )

    assert results is not None
    _, _, _, evidence_links = results

    matching_links = [
        item for item in evidence_links if item.hypothesis_id == hypothesis.hypothesis_id
    ]

    assert len(matching_links) == 2


def test_conflicting_duplicate_rolls_back_earlier_new_associations(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
    hypothesis_and_evidence: tuple[Hypothesis, EvidenceRecord],
) -> None:
    hypothesis, evidence = hypothesis_and_evidence

    second_evidence = EvidenceRecord(
        evidence_id=uuid4(),
        investigation_id=created_investigation.investigation_id,
        tool_execution_id=uuid4(),
        source="monitoring",
        payload={"connection_wait_time_ms": 5000},
    )

    with investigation_service._session_factory.begin() as session:
        EvidenceRepository(session).create(second_evidence)

    first_link = HypothesisEvidenceAssessment(
        hypothesis_id=hypothesis.hypothesis_id,
        evidence_id=evidence.evidence_id,
        role=HypothesisEvidenceRole.SUPPORTING,
        rationale="First valid association.",
    )

    conflicting_link_1 = HypothesisEvidenceAssessment(
        hypothesis_id=hypothesis.hypothesis_id,
        evidence_id=second_evidence.evidence_id,
        role=HypothesisEvidenceRole.SUPPORTING,
        rationale="Second association supports the hypothesis.",
    )

    conflicting_link_2 = HypothesisEvidenceAssessment(
        hypothesis_id=hypothesis.hypothesis_id,
        evidence_id=second_evidence.evidence_id,
        role=HypothesisEvidenceRole.CONTRADICTING,
        rationale="Second association contradicts the hypothesis.",
    )

    response = InvestigationResponse(
        decision=InvestigationDecision.CONTINUE_ASSESSMENT,
        rationale="Response contains a later conflicting association.",
        hypothesis_evidence_links=[
            first_link,
            conflicting_link_1,
            conflicting_link_2,
        ],
    )

    with pytest.raises(ValueError):
        investigation_service.process_investigation_findings(
            created_investigation.investigation_id,
            response,
        )

    results = investigation_service.get_investigation_results(
        created_investigation.investigation_id
    )

    assert results is not None
    _, _, _, evidence_links = results

    assert not any(
        item.hypothesis_id == hypothesis.hypothesis_id
        and item.evidence_id
        in {
            evidence.evidence_id,
            second_evidence.evidence_id,
        }
        for item in evidence_links
    )


@pytest.mark.parametrize(
    ("updated_role", "updated_rationale"),
    [
        (
            HypothesisEvidenceRole.CONTRADICTING,
            "The connection count does not support pool exhaustion.",
        ),
        (
            HypothesisEvidenceRole.SUPPORTING,
            "The connection count strongly supports pool exhaustion.",
        ),
        (
            HypothesisEvidenceRole.CONTRADICTING,
            "The connection count strongly contradicts pool exhaustion.",
        ),
    ],
    ids=[
        "role-only",
        "rationale-only",
        "role-and-rationale",
    ],
)
def test_existing_evidence_link_is_updated_when_fields_change(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
    hypothesis_and_evidence: tuple[Hypothesis, EvidenceRecord],
    updated_role: HypothesisEvidenceRole,
    updated_rationale: str,
) -> None:
    hypothesis, evidence = hypothesis_and_evidence

    original_link = HypothesisEvidenceAssessment(
        hypothesis_id=hypothesis.hypothesis_id,
        evidence_id=evidence.evidence_id,
        role=HypothesisEvidenceRole.SUPPORTING,
        rationale="The high connection count supports pool exhaustion.",
    )

    # Persist the original association.
    investigation_service.process_investigation_findings(
        created_investigation.investigation_id,
        InvestigationResponse(
            decision=InvestigationDecision.CONTINUE_ASSESSMENT,
            rationale="Initial assessment.",
            hypothesis_evidence_links=[original_link],
        ),
    )

    updated_link = original_link.model_copy(
        update={
            "role": updated_role,
            "rationale": updated_rationale,
        }
    )

    # Reassess the existing association with changed fields.
    investigation_service.process_investigation_findings(
        created_investigation.investigation_id,
        InvestigationResponse(
            decision=InvestigationDecision.CONTINUE_ASSESSMENT,
            rationale="Updated assessment.",
            hypothesis_evidence_links=[updated_link],
        ),
    )

    results = investigation_service.get_investigation_results(
        created_investigation.investigation_id
    )

    assert results is not None
    _, _, _, evidence_links = results

    matching_links = [
        item
        for item in evidence_links
        if item.hypothesis_id == hypothesis.hypothesis_id
        and item.evidence_id == evidence.evidence_id
    ]

    assert len(matching_links) == 1
    assert matching_links[0].role == updated_role
    assert matching_links[0].rationale == updated_rationale


def test_existing_evidence_link_is_not_updated_when_fields_are_unchanged(
    investigation_service: InvestigationService,
    created_investigation: Investigation,
    hypothesis_and_evidence: tuple[Hypothesis, EvidenceRecord],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    hypothesis, evidence = hypothesis_and_evidence

    link = HypothesisEvidenceAssessment(
        hypothesis_id=hypothesis.hypothesis_id,
        evidence_id=evidence.evidence_id,
        role=HypothesisEvidenceRole.SUPPORTING,
        rationale="The high connection count supports pool exhaustion.",
    )

    # Persist the original association.
    investigation_service.process_investigation_findings(
        created_investigation.investigation_id,
        InvestigationResponse(
            decision=InvestigationDecision.CONTINUE_ASSESSMENT,
            rationale="Initial assessment.",
            hypothesis_evidence_links=[link],
        ),
    )

    # Fail the test if the repository attempts an unnecessary update.
    def unexpected_update(*args: object, **kwargs: object) -> None:
        raise AssertionError("update_evidence_link should not be called for unchanged fields.")

    monkeypatch.setattr(
        service_module.HypothesisRepository,
        "update_evidence_link",
        unexpected_update,
    )

    # Reprocess the same association.
    investigation_service.process_investigation_findings(
        created_investigation.investigation_id,
        InvestigationResponse(
            decision=InvestigationDecision.CONTINUE_ASSESSMENT,
            rationale="Repeated assessment.",
            hypothesis_evidence_links=[link],
        ),
    )

    results = investigation_service.get_investigation_results(
        created_investigation.investigation_id
    )

    assert results is not None
    _, _, _, evidence_links = results

    matching_links = [
        item
        for item in evidence_links
        if item.hypothesis_id == hypothesis.hypothesis_id
        and item.evidence_id == evidence.evidence_id
    ]

    assert len(matching_links) == 1
    assert matching_links[0].role == link.role
    assert matching_links[0].rationale == link.rationale
