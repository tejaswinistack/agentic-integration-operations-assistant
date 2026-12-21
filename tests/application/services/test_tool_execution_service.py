import json
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from aioa.application.services import tool_execution_service
from aioa.application.services.tool_execution_service import ToolExecutionService
from aioa.domain.evidence import EvidenceRecord
from aioa.domain.investigation import Investigation
from aioa.domain.tool_execution import ToolExecution, ToolExecutionStatus
from aioa.persistence.models import Base
from aioa.persistence.repositories.evidence_repository import EvidenceRepository
from aioa.persistence.repositories.investigation_repository import InvestigationRepository
from aioa.persistence.repositories.tool_execution_repository import ToolExecutionRepository
from aioa.tools.api_gateway.transaction_tools import SearchApiTransactionLogsInput
from aioa.tools.monitoring.application_health_tools import GetApplicationHealthInput


@pytest.fixture
def db_session_factory() -> Generator[sessionmaker[Session]]:
    engine = create_engine("sqlite:///:memory:")

    Base.metadata.create_all(engine)

    yield sessionmaker(bind=engine)

    engine.dispose()


def test_successful_api_transaction_log_execution(
    db_session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:

    # 1. Create an investigation

    investigation_id = uuid4()

    investigation = Investigation(
        investigation_id=investigation_id,
        thread_id=str(uuid4()),
        display_id="AIOA-TEST-001",
        max_recovery_attempts=3,
        incident_context={
            "title": "Orders API HTTP 504",
            "description": "Orders API intermittently returning HTTP 504 errors",
            "source_application": "Orders API",
            "reference_id": None,
            "api_name": "CreateOrder",
            "api_endpoint": "/api/orders",
            "environment": "prod",
            "affected_systems": [],
            "correlation_ids": [],
            "time_window_start": None,
            "time_window_end": None,
        },
    )

    with db_session_factory.begin() as session:
        investigation_repo = InvestigationRepository(session)
        investigation_repo.create(investigation)

    # 2. Prepare a mocked LangChain tool response

    tool_response = {
        "source": "api_gateway.transaction_logs",
        "retrieval_status": "SUCCESS",
        "retrieved_at": "2026-12-21T10:30:00Z",
        "count": 2,
        "records": [
            {
                "timestamp": "2026-12-21T10:25:00+05:30",
                "msg_id": "MSG-001",
                "status": "504",
                "api": "CreateOrder",
            },
            {
                "timestamp": "2026-12-21T10:26:00+05:30",
                "msg_id": "MSG-002",
                "status": "504",
                "api": "CreateOrder",
            },
        ],
    }

    fake_tool = Mock()
    fake_tool.args_schema = SearchApiTransactionLogsInput
    fake_tool.invoke.return_value = json.dumps(tool_response)

    # 3. Replace external dependencies with test dependencies

    monkeypatch.setattr(
        tool_execution_service,
        "retrieve_tool",
        lambda tool_name: fake_tool,
    )

    monkeypatch.setattr(
        tool_execution_service,
        "get_session_factory",
        lambda: db_session_factory,
    )

    service = ToolExecutionService()

    # 4. Execute the tool

    execution, evidence_records = service.execute_tool(
        investigation_id=investigation_id,
        tool_name="search_api_transaction_logs",
        tool_arguments={
            "msg_id": "MSG-001",
            "status": "504",
        },
    )

    # 5. Validate tool execution result

    assert isinstance(execution, ToolExecution)
    assert execution.status == ToolExecutionStatus.SUCCEEDED
    assert execution.investigation_id == investigation_id
    assert execution.tool_name == "search_api_transaction_logs"
    assert execution.started_at is not None
    assert execution.completed_at is not None
    assert execution.duration_ms is not None
    assert execution.result_count == 2
    assert execution.error_code is None

    # 6. Validate normalized tool arguments

    fake_tool.invoke.assert_called_once()

    assert execution.input_parameters["msg_id"] == "MSG-001"
    assert execution.input_parameters["status"] == "504"
    assert execution.input_parameters["limit"] == 20

    # 7. Validate returned evidence records

    assert len(evidence_records) == 2

    for evidence in evidence_records:
        assert isinstance(evidence, EvidenceRecord)
        assert evidence.investigation_id == investigation_id
        assert evidence.tool_execution_id == execution.tool_execution_id
        assert evidence.source == "api_gateway.transaction_logs"

    assert evidence_records[0].payload["msg_id"] == "MSG-001"
    assert evidence_records[1].payload["msg_id"] == "MSG-002"

    # 8. Validate observation timestamps

    assert evidence_records[0].observed_at == datetime(2026, 12, 21, 4, 55, tzinfo=UTC)

    assert evidence_records[1].observed_at == datetime(2026, 12, 21, 4, 56, tzinfo=UTC)

    # 9. Verify permanent database persistence

    with db_session_factory() as session:
        stored_execution = ToolExecutionRepository(session).get_by_id(execution.tool_execution_id)

        stored_evidence = EvidenceRepository(session).list_by_tool_execution_id(
            execution.tool_execution_id
        )

    assert stored_execution is not None
    assert stored_execution.status == ToolExecutionStatus.SUCCEEDED
    assert stored_execution.result_count == 2

    assert len(stored_evidence) == 2


def test_successful_application_health_execution(
    db_session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:

    # 1. Create an investigation

    investigation_id = uuid4()

    investigation = Investigation(
        investigation_id=investigation_id,
        thread_id=str(uuid4()),
        display_id="AIOA-TEST-002",
        max_recovery_attempts=3,
        incident_context={
            "title": "Orders API HTTP 504",
            "description": "Orders API intermittently returning HTTP 504 errors",
            "source_application": "Orders API",
            "reference_id": None,
            "api_name": "CreateOrder",
            "api_endpoint": "/api/orders",
            "environment": "prod",
            "affected_systems": [],
            "correlation_ids": [],
            "time_window_start": None,
            "time_window_end": None,
        },
    )

    with db_session_factory.begin() as session:
        InvestigationRepository(session).create(investigation)

    # 2. Prepare a mocked monitoring response

    tool_response = {
        "source": "monitoring.application_health",
        "retrieval_status": "SUCCESS",
        "checked_at": "2026-12-21T10:31:00Z",
        "data": {
            "application_id": "is-int-01",
            "application_name": "Integration Server 01",
            "application_type": "INTEGRATION_SERVER",
            "environment": "prod",
            "status": "DEGRADED",
            "checks": {
                "process": {
                    "status": "UP",
                    "message": "Integration Server process is running.",
                },
                "readiness": {
                    "status": "DEGRADED",
                    "message": "Worker-thread capacity is running low.",
                },
            },
            "observed_at": "2026-12-21T10:30:00Z",
        },
    }

    fake_tool = Mock()
    fake_tool.args_schema = GetApplicationHealthInput
    fake_tool.invoke.return_value = json.dumps(tool_response)

    # 3. Replace external dependencies with test dependencies

    monkeypatch.setattr(
        tool_execution_service,
        "retrieve_tool",
        lambda tool_name: fake_tool,
    )

    monkeypatch.setattr(
        tool_execution_service,
        "get_session_factory",
        lambda: db_session_factory,
    )

    service = ToolExecutionService()

    # 4. Execute the monitoring tool

    execution, evidence_records = service.execute_tool(
        investigation_id=investigation_id,
        tool_name="get_application_health",
        tool_arguments={
            "application_id": "is-int-01",
            "environment": "prod",
        },
    )

    # 5. Validate execution result

    assert execution.status == ToolExecutionStatus.SUCCEEDED
    assert execution.tool_name == "get_application_health"
    assert execution.result_count == 1
    assert execution.error_code is None

    # 6. Validate evidence record

    assert len(evidence_records) == 1

    evidence = evidence_records[0]

    assert evidence.source == "monitoring.application_health"
    assert evidence.investigation_id == investigation_id
    assert evidence.tool_execution_id == execution.tool_execution_id

    # Preserve the original monitoring payload
    assert evidence.payload["status"] == "DEGRADED"

    # Observation timestamp should be normalized to UTC
    assert evidence.observed_at == datetime(2026, 12, 21, 10, 30, tzinfo=UTC)

    # 7. Verify permanent persistence

    with db_session_factory() as session:
        stored_execution = ToolExecutionRepository(session).get_by_id(execution.tool_execution_id)

        stored_evidence = EvidenceRepository(session).list_by_tool_execution_id(
            execution.tool_execution_id
        )

    assert stored_execution is not None
    assert stored_execution.status == ToolExecutionStatus.SUCCEEDED
    assert stored_execution.result_count == 1

    assert len(stored_evidence) == 1
    assert stored_evidence[0].payload["status"] == "DEGRADED"


def test_successful_execution_with_no_matching_records(
    db_session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. Create an investigation

    investigation_id = uuid4()

    investigation = Investigation(
        investigation_id=investigation_id,
        thread_id=str(uuid4()),
        display_id="AIOA-TEST-003",
        max_recovery_attempts=3,
        incident_context={
            "title": "Orders API HTTP 504",
            "description": "Orders API intermittently returning HTTP 504 errors",
            "source_application": "Orders API",
            "reference_id": None,
            "api_name": "CreateOrder",
            "api_endpoint": "/api/orders",
            "environment": "prod",
            "affected_systems": [],
            "correlation_ids": [],
            "time_window_start": None,
            "time_window_end": None,
        },
    )

    with db_session_factory.begin() as session:
        InvestigationRepository(session).create(investigation)

    # 2. Simulate a successful response with no matching records

    tool_response = {
        "source": "api_gateway.transaction_logs",
        "retrieval_status": "SUCCESS",
        "retrieved_at": "2026-12-21T10:35:00Z",
        "count": 0,
        "records": [],
    }

    fake_tool = Mock()
    fake_tool.args_schema = SearchApiTransactionLogsInput
    fake_tool.invoke.return_value = json.dumps(tool_response)

    # 3. Mock external dependencies

    monkeypatch.setattr(
        tool_execution_service,
        "retrieve_tool",
        lambda tool_name: fake_tool,
    )

    monkeypatch.setattr(
        tool_execution_service,
        "get_session_factory",
        lambda: db_session_factory,
    )

    service = ToolExecutionService()

    # 4. Execute the tool

    execution, evidence_records = service.execute_tool(
        investigation_id=investigation_id,
        tool_name="search_api_transaction_logs",
        tool_arguments={
            "msg_id": "MSG-NOT-FOUND",
            "status": "504",
        },
    )

    # 5. Validate execution outcome

    assert execution.status == ToolExecutionStatus.SUCCEEDED
    assert execution.result_count == 0
    assert execution.error_code is None
    assert execution.error_message is None

    # 6. No evidence records should be created

    assert evidence_records == []

    # 7. Verify persistence

    with db_session_factory() as session:
        stored_execution = ToolExecutionRepository(session).get_by_id(execution.tool_execution_id)

        stored_evidence = EvidenceRepository(session).list_by_tool_execution_id(
            execution.tool_execution_id
        )

    assert stored_execution is not None
    assert stored_execution.status == ToolExecutionStatus.SUCCEEDED
    assert stored_execution.result_count == 0
    assert stored_evidence == []


def test_tool_execution_timeout_is_persisted(
    db_session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. Create an investigation

    investigation_id = uuid4()

    investigation = Investigation(
        investigation_id=investigation_id,
        thread_id=str(uuid4()),
        display_id="AIOA-TEST-004",
        max_recovery_attempts=3,
        incident_context={
            "title": "Orders API HTTP 504",
            "description": "Orders API intermittently returning HTTP 504 errors",
            "source_application": "Orders API",
            "reference_id": None,
            "api_name": "CreateOrder",
            "api_endpoint": "/api/orders",
            "environment": "prod",
            "affected_systems": [],
            "correlation_ids": [],
            "time_window_start": None,
            "time_window_end": None,
        },
    )

    with db_session_factory.begin() as session:
        InvestigationRepository(session).create(investigation)

    # 2. Simulate a tool invocation timeout

    fake_tool = Mock()
    fake_tool.args_schema = SearchApiTransactionLogsInput
    fake_tool.invoke.side_effect = TimeoutError("Simulated tool timeout")

    # 3. Mock external dependencies

    monkeypatch.setattr(
        tool_execution_service,
        "retrieve_tool",
        lambda tool_name: fake_tool,
    )

    monkeypatch.setattr(
        tool_execution_service,
        "get_session_factory",
        lambda: db_session_factory,
    )

    service = ToolExecutionService()

    # 4. Execute the tool

    execution, evidence_records = service.execute_tool(
        investigation_id=investigation_id,
        tool_name="search_api_transaction_logs",
        tool_arguments={
            "msg_id": "MSG-001",
            "status": "504",
        },
    )

    # 5. Validate timeout outcome

    assert execution.status == ToolExecutionStatus.TIMED_OUT
    assert execution.error_code == "TimeoutError"
    assert execution.error_message is not None
    assert execution.completed_at is not None
    assert execution.duration_ms is not None
    assert execution.result_count == 0

    # 6. No evidence should be generated

    assert evidence_records == []

    # 7. Verify permanent persistence

    with db_session_factory() as session:
        stored_execution = ToolExecutionRepository(session).get_by_id(execution.tool_execution_id)

        stored_evidence = EvidenceRepository(session).list_by_tool_execution_id(
            execution.tool_execution_id
        )

    assert stored_execution is not None
    assert stored_execution.status == ToolExecutionStatus.TIMED_OUT
    assert stored_execution.error_code == "TimeoutError"
    assert stored_execution.completed_at is not None
    assert stored_evidence == []


def test_tool_invocation_exception_is_persisted(
    db_session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. Create an investigation

    investigation_id = uuid4()

    investigation = Investigation(
        investigation_id=investigation_id,
        thread_id=str(uuid4()),
        display_id="AIOA-TEST-005",
        max_recovery_attempts=3,
        incident_context={
            "title": "Orders API HTTP 504",
            "description": "Orders API intermittently returning HTTP 504 errors",
            "source_application": "Orders API",
            "reference_id": None,
            "api_name": "CreateOrder",
            "api_endpoint": "/api/orders",
            "environment": "prod",
            "affected_systems": [],
            "correlation_ids": [],
            "time_window_start": None,
            "time_window_end": None,
        },
    )

    with db_session_factory.begin() as session:
        InvestigationRepository(session).create(investigation)

    # 2. Simulate an unexpected tool exception

    fake_tool = Mock()
    fake_tool.args_schema = SearchApiTransactionLogsInput
    fake_tool.invoke.side_effect = RuntimeError("Simulated tool failure")

    # 3. Mock external dependencies

    monkeypatch.setattr(
        tool_execution_service,
        "retrieve_tool",
        lambda tool_name: fake_tool,
    )

    monkeypatch.setattr(
        tool_execution_service,
        "get_session_factory",
        lambda: db_session_factory,
    )

    service = ToolExecutionService()

    # 4. Execute the tool

    execution, evidence_records = service.execute_tool(
        investigation_id=investigation_id,
        tool_name="search_api_transaction_logs",
        tool_arguments={
            "msg_id": "MSG-001",
            "status": "504",
        },
    )

    # 5. Validate failure outcome

    assert execution.status == ToolExecutionStatus.FAILED
    assert execution.error_code == "RuntimeError"
    assert execution.error_message is not None
    assert execution.completed_at is not None
    assert execution.duration_ms is not None
    assert execution.result_count == 0

    # 6. No evidence should be generated

    assert evidence_records == []

    # 7. Verify permanent persistence

    with db_session_factory() as session:
        stored_execution = ToolExecutionRepository(session).get_by_id(execution.tool_execution_id)

        stored_evidence = EvidenceRepository(session).list_by_tool_execution_id(
            execution.tool_execution_id
        )

    assert stored_execution is not None
    assert stored_execution.status == ToolExecutionStatus.FAILED
    assert stored_execution.error_code == "RuntimeError"
    assert stored_execution.completed_at is not None
    assert stored_evidence == []


@pytest.mark.parametrize(
    ("retrieval_status", "expected_status"),
    [
        ("TIMEOUT", ToolExecutionStatus.TIMED_OUT),
        ("HTTP_ERROR", ToolExecutionStatus.FAILED),
    ],
)
def test_monitoring_retrieval_errors_are_persisted(
    retrieval_status: str,
    expected_status: ToolExecutionStatus,
    db_session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. Create an investigation

    investigation_id = uuid4()

    investigation = Investigation(
        investigation_id=investigation_id,
        thread_id=str(uuid4()),
        display_id="AIOA-TEST-006",
        max_recovery_attempts=3,
        incident_context={
            "title": "Orders API HTTP 504",
            "description": "Orders API intermittently returning HTTP 504 errors",
            "source_application": "Orders API",
            "reference_id": None,
            "api_name": "CreateOrder",
            "api_endpoint": "/api/orders",
            "environment": "prod",
            "affected_systems": [],
            "correlation_ids": [],
            "time_window_start": None,
            "time_window_end": None,
        },
    )

    with db_session_factory.begin() as session:
        InvestigationRepository(session).create(investigation)

    # 2. Simulate a structured monitoring retrieval error

    tool_response = {
        "source": "monitoring.application_health",
        "retrieval_status": retrieval_status,
        "checked_at": "2026-12-21T10:40:00Z",
        "error": {
            "message": f"Simulated monitoring API {retrieval_status} error",
            "status_code": 503 if retrieval_status == "HTTP_ERROR" else None,
        },
    }

    fake_tool = Mock()
    fake_tool.args_schema = GetApplicationHealthInput
    fake_tool.invoke.return_value = json.dumps(tool_response)

    # 3. Mock external dependencies

    monkeypatch.setattr(
        tool_execution_service,
        "retrieve_tool",
        lambda tool_name: fake_tool,
    )

    monkeypatch.setattr(
        tool_execution_service,
        "get_session_factory",
        lambda: db_session_factory,
    )

    service = ToolExecutionService()

    # 4. Execute the monitoring tool

    execution, evidence_records = service.execute_tool(
        investigation_id=investigation_id,
        tool_name="get_application_health",
        tool_arguments={
            "application_id": "is-int-01",
            "environment": "prod",
        },
    )

    # 5. Validate execution outcome

    assert execution.status == expected_status
    assert execution.error_code == retrieval_status
    assert execution.error_message == (f"Simulated monitoring API {retrieval_status} error")
    assert execution.completed_at is not None
    assert execution.duration_ms is not None
    assert execution.result_count == 0

    # 6. No evidence should be created

    assert evidence_records == []

    # 7. Verify permanent persistence

    with db_session_factory() as session:
        stored_execution = ToolExecutionRepository(session).get_by_id(execution.tool_execution_id)

        stored_evidence = EvidenceRepository(session).list_by_tool_execution_id(
            execution.tool_execution_id
        )

    assert stored_execution is not None
    assert stored_execution.status == expected_status
    assert stored_execution.error_code == retrieval_status
    assert stored_evidence == []


@pytest.mark.parametrize(
    "raw_tool_result",
    [
        "not valid json",
        "[]",
    ],
    ids=[
        "invalid-json",
        "unexpected-response-structure",
    ],
)
def test_invalid_tool_response_is_persisted_as_failure(
    raw_tool_result: str,
    db_session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. Create an investigation

    investigation_id = uuid4()

    investigation = Investigation(
        investigation_id=investigation_id,
        thread_id=str(uuid4()),
        display_id="AIOA-TEST-007",
        max_recovery_attempts=3,
        incident_context={
            "title": "Orders API HTTP 504",
            "description": "Orders API intermittently returning HTTP 504 errors",
            "source_application": "Orders API",
            "reference_id": None,
            "api_name": "CreateOrder",
            "api_endpoint": "/api/orders",
            "environment": "prod",
            "affected_systems": [],
            "correlation_ids": [],
            "time_window_start": None,
            "time_window_end": None,
        },
    )

    with db_session_factory.begin() as session:
        InvestigationRepository(session).create(investigation)

    # 2. Simulate an invalid tool response

    fake_tool = Mock()
    fake_tool.args_schema = SearchApiTransactionLogsInput
    fake_tool.invoke.return_value = raw_tool_result

    # 3. Mock external dependencies

    monkeypatch.setattr(
        tool_execution_service,
        "retrieve_tool",
        lambda tool_name: fake_tool,
    )

    monkeypatch.setattr(
        tool_execution_service,
        "get_session_factory",
        lambda: db_session_factory,
    )

    service = ToolExecutionService()

    # 4. Execute the tool

    execution, evidence_records = service.execute_tool(
        investigation_id=investigation_id,
        tool_name="search_api_transaction_logs",
        tool_arguments={
            "msg_id": "MSG-001",
            "status": "504",
        },
    )

    # 5. Validate execution outcome

    assert execution.status == ToolExecutionStatus.FAILED
    assert execution.error_code == "INVALID_TOOL_RESPONSE"
    assert execution.error_message is not None
    assert execution.completed_at is not None
    assert execution.duration_ms is not None
    assert execution.result_count == 0

    # 6. No evidence should be generated

    assert evidence_records == []

    # 7. Verify permanent persistence

    with db_session_factory() as session:
        stored_execution = ToolExecutionRepository(session).get_by_id(
            execution.tool_execution_id
        )

        stored_evidence = EvidenceRepository(session).list_by_tool_execution_id(
            execution.tool_execution_id
        )

    assert stored_execution is not None
    assert stored_execution.status == ToolExecutionStatus.FAILED
    assert stored_execution.error_code == "INVALID_TOOL_RESPONSE"
    assert stored_evidence == []

def test_tool_response_with_mismatched_source_is_rejected(
    db_session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. Create an investigation

    investigation_id = uuid4()

    investigation = Investigation(
        investigation_id=investigation_id,
        thread_id=str(uuid4()),
        display_id="AIOA-TEST-008",
        max_recovery_attempts=3,
        incident_context={
            "title": "Orders API HTTP 504",
            "description": "Orders API intermittently returning HTTP 504 errors",
            "source_application": "Orders API",
            "reference_id": None,
            "api_name": "CreateOrder",
            "api_endpoint": "/api/orders",
            "environment": "prod",
            "affected_systems": [],
            "correlation_ids": [],
            "time_window_start": None,
            "time_window_end": None,
        },
    )

    with db_session_factory.begin() as session:
        InvestigationRepository(session).create(investigation)

    # 2. Simulate a response with an unexpected evidence source

    tool_response = {
        "source": "monitoring.application_health",
        "retrieval_status": "SUCCESS",
        "checked_at": "2026-12-21T10:45:00Z",
        "data": {
            "application_id": "is-int-01",
            "status": "DEGRADED",
        },
    }

    fake_tool = Mock()
    fake_tool.args_schema = SearchApiTransactionLogsInput
    fake_tool.invoke.return_value = json.dumps(tool_response)

    # 3. Mock external dependencies

    monkeypatch.setattr(
        tool_execution_service,
        "retrieve_tool",
        lambda tool_name: fake_tool,
    )

    monkeypatch.setattr(
        tool_execution_service,
        "get_session_factory",
        lambda: db_session_factory,
    )

    service = ToolExecutionService()

    # 4. Execute the API transaction log tool

    execution, evidence_records = service.execute_tool(
        investigation_id=investigation_id,
        tool_name="search_api_transaction_logs",
        tool_arguments={
            "msg_id": "MSG-001",
            "status": "504",
        },
    )

    # 5. Validate rejection

    assert execution.status == ToolExecutionStatus.FAILED
    assert execution.error_code == "INVALID_TOOL_RESPONSE"
    assert execution.completed_at is not None
    assert execution.result_count == 0

    # 6. No evidence should be persisted

    assert evidence_records == []

    # 7. Verify permanent persistence

    with db_session_factory() as session:
        stored_execution = ToolExecutionRepository(session).get_by_id(
            execution.tool_execution_id
        )

        stored_evidence = EvidenceRepository(session).list_by_tool_execution_id(
            execution.tool_execution_id
        )

    assert stored_execution is not None
    assert stored_execution.status == ToolExecutionStatus.FAILED
    assert stored_execution.error_code == "INVALID_TOOL_RESPONSE"
    assert stored_evidence == []

def _create_test_investigation(
    db_session_factory: sessionmaker[Session],
    display_id: str,
) -> UUID:
    investigation_id = uuid4()

    investigation = Investigation(
        investigation_id=investigation_id,
        thread_id=str(uuid4()),
        display_id=display_id,
        max_recovery_attempts=3,
        incident_context={
            "title": "Orders API HTTP 504",
            "description": "Orders API intermittently returning HTTP 504 errors",
            "source_application": "Orders API",
            "reference_id": None,
            "api_name": "CreateOrder",
            "api_endpoint": "/api/orders",
            "environment": "prod",
            "affected_systems": [],
            "correlation_ids": [],
            "time_window_start": None,
            "time_window_end": None,
        },
    )

    with db_session_factory.begin() as session:
        InvestigationRepository(session).create(investigation)

    return investigation_id


def _create_previous_tool_execution(
    db_session_factory: sessionmaker[Session],
    investigation_id: UUID,
) -> UUID:
    requested_at = datetime.now(UTC) - timedelta(minutes=3)

    previous_execution = ToolExecution(
        tool_execution_id=uuid4(),
        investigation_id=investigation_id,
        tool_name="search_api_transaction_logs",
        input_parameters={
            "msg_id": "MSG-001",
            "status": "504",
            "limit": 20,
        },
        request_fingerprint="a" * 64,
        status=ToolExecutionStatus.SUCCEEDED,
        requested_at=requested_at,
        started_at=requested_at + timedelta(seconds=1),
        completed_at=requested_at + timedelta(seconds=2),
        duration_ms=1000,
        result_count=0,
    )

    with db_session_factory.begin() as session:
        ToolExecutionRepository(session).create(previous_execution)

    return previous_execution.tool_execution_id

def test_invalid_tool_arguments_are_rejected(
    db_session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    investigation_id = _create_test_investigation(
        db_session_factory,
        "AIOA-TEST-009",
    )

    fake_tool = Mock()
    fake_tool.args_schema = SearchApiTransactionLogsInput

    monkeypatch.setattr(
        tool_execution_service,
        "retrieve_tool",
        lambda tool_name: fake_tool,
    )

    monkeypatch.setattr(
        tool_execution_service,
        "get_session_factory",
        lambda: db_session_factory,
    )

    service = ToolExecutionService()

    with pytest.raises(ValidationError):
        service.execute_tool(
            investigation_id=investigation_id,
            tool_name="search_api_transaction_logs",
            tool_arguments={
                "msg_id": "MSG-001",
                "status": "504",
                "limit": "not-a-number",
            },
        )

    # Tool must not be invoked
    fake_tool.invoke.assert_not_called()

    # No execution record should be created
    with db_session_factory() as session:
        executions = ToolExecutionRepository(
            session
        ).list_by_investigation_id(investigation_id)

    assert executions == []

def test_valid_retry_execution_persists_retry_lineage(
    db_session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    investigation_id = _create_test_investigation(
        db_session_factory,
        "AIOA-TEST-010",
    )

    previous_execution_id = _create_previous_tool_execution(
        db_session_factory,
        investigation_id,
    )

    tool_response = {
        "source": "api_gateway.transaction_logs",
        "retrieval_status": "SUCCESS",
        "retrieved_at": "2026-12-21T11:00:00Z",
        "count": 0,
        "records": [],
    }

    fake_tool = Mock()
    fake_tool.args_schema = SearchApiTransactionLogsInput
    fake_tool.invoke.return_value = json.dumps(tool_response)

    monkeypatch.setattr(
        tool_execution_service,
        "retrieve_tool",
        lambda tool_name: fake_tool,
    )

    monkeypatch.setattr(
        tool_execution_service,
        "get_session_factory",
        lambda: db_session_factory,
    )

    service = ToolExecutionService()

    execution, evidence_records = service.execute_tool(
        investigation_id=investigation_id,
        tool_name="search_api_transaction_logs",
        tool_arguments={
            "msg_id": "MSG-001",
            "status": "504",
        },
        retry_of_tool_execution_id=previous_execution_id,
    )

    assert execution.status == ToolExecutionStatus.SUCCEEDED
    assert execution.retry_of_tool_execution_id == previous_execution_id
    assert evidence_records == []

    with db_session_factory() as session:
        stored_execution = ToolExecutionRepository(session).get_by_id(
            execution.tool_execution_id
        )

    assert stored_execution is not None
    assert stored_execution.retry_of_tool_execution_id == previous_execution_id

@pytest.mark.parametrize(
    ("retry_reference_type", "expected_error"),
    [
        ("nonexistent", "does not exist"),
        ("different_investigation", "same investigation"),
    ],
)
def test_invalid_retry_references_are_rejected(
    retry_reference_type: str,
    expected_error: str,
    db_session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    investigation_id = _create_test_investigation(
        db_session_factory,
        "AIOA-TEST-011",
    )

    if retry_reference_type == "nonexistent":
        retry_execution_id = uuid4()

    else:
        another_investigation_id = _create_test_investigation(
            db_session_factory,
            "AIOA-TEST-012",
        )

        retry_execution_id = _create_previous_tool_execution(
            db_session_factory,
            another_investigation_id,
        )

    fake_tool = Mock()
    fake_tool.args_schema = SearchApiTransactionLogsInput

    monkeypatch.setattr(
        tool_execution_service,
        "retrieve_tool",
        lambda tool_name: fake_tool,
    )

    monkeypatch.setattr(
        tool_execution_service,
        "get_session_factory",
        lambda: db_session_factory,
    )

    service = ToolExecutionService()

    with pytest.raises(ValueError, match=expected_error):
        service.execute_tool(
            investigation_id=investigation_id,
            tool_name="search_api_transaction_logs",
            tool_arguments={
                "msg_id": "MSG-001",
                "status": "504",
            },
            retry_of_tool_execution_id=retry_execution_id,
        )

    # Tool must not be invoked
    fake_tool.invoke.assert_not_called()

    # Rejected retry must not create a new execution
    with db_session_factory() as session:
        executions = ToolExecutionRepository(
            session
        ).list_by_investigation_id(investigation_id)

    assert executions == []