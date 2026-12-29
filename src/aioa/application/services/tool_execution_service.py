# Objective of this function

# 1. llm sneds the tool name and corresponding args to execute the tool
# 2. verify if that tool is registerd in tool registry
# 3. check if provided investigation id and retry ref id(if provided) is valid
# 4. validate if llm provided tool args align with chema args defined for tool
# 5. create tool object as per ToolExecution domain and persist it to DB
# 6. call the actual tool and get response.
# 7. validate the response data, collect evidence and store in evidence db
# 8. update tool exec db with status and all other remaining tool exec details.
# 9. respond back to llm agent with updated tool execution details and evidences.


import hashlib
import json
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID, uuid4

import httpx
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from aioa.domain.evidence import EvidenceRecord
from aioa.domain.tool_execution import ToolExecution, ToolExecutionStatus
from aioa.evidence_sources.common.log_utils import parse_log_timestamp
from aioa.persistence.database import get_session_factory
from aioa.persistence.repositories.evidence_repository import EvidenceRepository
from aioa.persistence.repositories.investigation_repository import InvestigationRepository
from aioa.persistence.repositories.tool_execution_repository import ToolExecutionRepository
from aioa.tools.registry import retrieve_tool

SOURCE_PAYLOAD_TYPES = {
    "api_gateway.transaction_logs": "records",
    "api_gateway.runtime_logs": "records",
    "api_gateway.policy_logs": "records",
    "integration_platform.runtime_logs": "records",
    "integration_platform.application_logs": "records",
    "cicd.jenkins_build_evidence": "records",
    "monitoring.application_health": "data",
    "monitoring.component_health": "data",
}

SOURCE_OBSERVED_AT_FIELDS: dict[str, str | None] = {
    "api_gateway.transaction_logs": "timestamp",
    "api_gateway.runtime_logs": "timestamp",
    "api_gateway.policy_logs": "timestamp",
    "integration_platform.runtime_logs": "timestamp",
    "integration_platform.application_logs": "timestamp",
    "cicd.jenkins_build_evidence": None,
    "monitoring.application_health": "observed_at",
    "monitoring.component_health": "observed_at",
}

TOOL_EXPECTED_SOURCES = {
    "search_api_transaction_logs": "api_gateway.transaction_logs",
    "search_gateway_runtime_logs": "api_gateway.runtime_logs",
    "search_gateway_policy_logs": "api_gateway.policy_logs",
    "search_integration_server_runtime_logs": "integration_platform.runtime_logs",
    "search_integration_app_logs": "integration_platform.application_logs",
    "search_jenkins_build_evidence": "cicd.jenkins_build_evidence",
    "get_application_health": "monitoring.application_health",
    "get_component_health": "monitoring.component_health",
}


class ToolExecutionService:
    def __init__(self) -> None:

        # get session factory
        self._session_factory = get_session_factory()

    # generate a deterministic fingerprint
    # for every new tool execution req | for duplicate detection
    def _generate_request_fingerprint(
        self,
        investigation_id: UUID,
        tool_name: str,
        normalized_arguments: dict[str, Any],
    ) -> str:

        # 1. Construct the request data
        fingerprint_payload = {
            "investigation_id": str(investigation_id),
            "tool_name": tool_name,
            "arguments": normalized_arguments,
        }

        # 2. Convert to canonical JSON
        canonical_payload = json.dumps(
            fingerprint_payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )

        # 3. Generate SHA-256 hash
        fingerprint = hashlib.sha256(canonical_payload.encode("utf-8")).hexdigest()

        return fingerprint

    def _extract_observed_at(
        self,
        source: str,
        evidence_payload: dict[str, Any],
    ) -> datetime | None:

        # Identify the original observation timestamp field
        timestamp_field = SOURCE_OBSERVED_AT_FIELDS.get(source)

        # Source does not have a single observation timestamp
        if timestamp_field is None:
            return None

        # Extract timestamp from original evidence payload
        timestamp_value = evidence_payload.get(timestamp_field)

        # Timestamp is optional
        if timestamp_value is None:
            return None

        if not isinstance(timestamp_value, str):
            return None

        # Parse timestamp and normalize timezone
        try:
            return parse_log_timestamp(timestamp_value)
        except ValueError:
            return None

    def _persist_execution_failure(
        self,
        execution: ToolExecution,
        status: ToolExecutionStatus,
        error_code: str | None,
        error_message: str | None,
    ) -> tuple[ToolExecution, list[EvidenceRecord]]:

        # 1. Capture completion timestamp
        completed_at = datetime.now(UTC)

        if execution.started_at is None:
            raise RuntimeError("Tool execution start timestamp is missing")

        # 2. Calculate execution duration
        duration_ms = int((completed_at - execution.started_at).total_seconds() * 1000)

        # 3. Construct updated execution object
        failed_execution = execution.model_copy(
            update={
                "status": status,
                "completed_at": completed_at,
                "duration_ms": duration_ms,
                "result_count": 0,
                "error_code": error_code,
                "error_message": error_message,
            }
        )

        # 4. Persist failure status
        with self._session_factory.begin() as session:
            tool_execution_repo = ToolExecutionRepository(session)

            updated_execution = tool_execution_repo.update(failed_execution)

            if updated_execution is None:
                raise RuntimeError("Failed to persist tool execution failure")

        return updated_execution, []

    # define tool execution validation, domain object creation and persistance
    def execute_tool(
        self,
        investigation_id: UUID,
        tool_name: str,
        tool_arguments: dict[str, Any],
        retry_of_tool_execution_id: UUID | None = None,
    ) -> tuple[ToolExecution, list[EvidenceRecord]]:

        # capture time of tool exec request initiation
        requested_at = datetime.now(UTC)

        # 1. Validate if tool is registered

        # get Basetool from tool registry
        tool = retrieve_tool(tool_name)

        if tool is None:
            raise ValueError(f"Tool '{tool_name}' is not registered")

        # 2. Validate if Investigation id and retry reference is valid

        with self._session_factory() as session:
            investigation_repo = InvestigationRepository(session)
            investigation = investigation_repo.get_by_id(investigation_id)

            if investigation is None:
                raise ValueError(f"Investigation '{investigation_id}' does not exist")

            if retry_of_tool_execution_id is not None:
                tool_exec_repository = ToolExecutionRepository(session)
                previous_execution = tool_exec_repository.get_by_id(retry_of_tool_execution_id)

                if previous_execution is None:
                    raise ValueError(
                        f"Previous tool execution '{retry_of_tool_execution_id}' does not exist"
                    )

                if previous_execution.investigation_id != investigation_id:
                    raise ValueError("Retry execution must belong to the same investigation")

                if previous_execution.requested_at >= requested_at:
                    raise ValueError("Retry reference must point to an earlier tool execution")

        # 3. Validate and normalize tool arguments

        args_schema = tool.args_schema

        if not isinstance(args_schema, type) or not issubclass(args_schema, BaseModel):
            raise TypeError(f"Tool '{tool_name}' must define a Pydantic v2 input schema")

        pydantic_schema = cast(type[BaseModel], args_schema)

        validated_arguments = pydantic_schema.model_validate(tool_arguments)
        normalized_arguments = validated_arguments.model_dump(mode="json")

        # 4. Generate request fingerprint
        request_fingerprint = self._generate_request_fingerprint(
            investigation_id, tool_name, normalized_arguments
        )

        # 5. construct tool execution domain object

        tool_exec_object = ToolExecution(
            tool_execution_id=uuid4(),
            investigation_id=investigation_id,
            tool_name=tool_name,
            input_parameters=normalized_arguments,
            request_fingerprint=request_fingerprint,
            retry_of_tool_execution_id=retry_of_tool_execution_id,
            status=ToolExecutionStatus.RUNNING,
            requested_at=requested_at,
            started_at=datetime.now(UTC),
        )

        # 6. persist the tool execution before invoking the tool

        with self._session_factory.begin() as session:
            tool_execution_repo = ToolExecutionRepository(session)
            persisted_tool_execution = tool_execution_repo.create(tool_exec_object)

        # 7. Invoke the registered LangChain tool

        failure_status: ToolExecutionStatus | None = None
        error_code: str | None = None
        error_message: str | None = None

        try:
            raw_tool_result = tool.invoke(normalized_arguments)

        except (httpx.TimeoutException, TimeoutError) as exc:
            failure_status = ToolExecutionStatus.TIMED_OUT
            error_code = type(exc).__name__
            error_message = f"Tool invocation timed out: {exc}."

        except Exception as exc:
            failure_status = ToolExecutionStatus.FAILED
            error_code = type(exc).__name__
            error_message = f"Tool invocation failed: {exc}."

        # Persist invocation failure, if any

        if failure_status is not None:
            return self._persist_execution_failure(
                execution=persisted_tool_execution,
                status=failure_status,
                error_code=error_code,
                error_message=error_message,
            )

        # 8. Deserialize the JSON response returned by the tool

        try:
            tool_response = json.loads(raw_tool_result)

        except (json.JSONDecodeError, TypeError) as exc:
            return self._persist_execution_failure(
                execution=persisted_tool_execution,
                status=ToolExecutionStatus.FAILED,
                error_code="INVALID_TOOL_RESPONSE",
                error_message=f"Tool returned an invalid JSON response: {exc}",
            )

        if not isinstance(tool_response, dict):
            return self._persist_execution_failure(
                execution=persisted_tool_execution,
                status=ToolExecutionStatus.FAILED,
                error_code="INVALID_TOOL_RESPONSE",
                error_message="Tool response must be a JSON object.",
            )

        # 9. Extract and validate response metadata

        source = tool_response.get("source")
        retrieval_status = tool_response.get("retrieval_status")

        # Validate source
        if not isinstance(source, str) or not source.strip():
            return self._persist_execution_failure(
                execution=persisted_tool_execution,
                status=ToolExecutionStatus.FAILED,
                error_code="INVALID_TOOL_RESPONSE",
                error_message="Tool response contains an invalid source.",
            )

        source = source.strip()

        expected_source = TOOL_EXPECTED_SOURCES.get(tool_name)

        if source != expected_source:
            return self._persist_execution_failure(
                execution=persisted_tool_execution,
                status=ToolExecutionStatus.FAILED,
                error_code="INVALID_TOOL_RESPONSE",
                error_message="Tool response source does not match the selected tool.",
            )

        # Validate retrieval status
        if not isinstance(retrieval_status, str) or not retrieval_status.strip():
            return self._persist_execution_failure(
                execution=persisted_tool_execution,
                status=ToolExecutionStatus.FAILED,
                error_code="INVALID_TOOL_RESPONSE",
                error_message="Tool response contains an invalid retrieval status.",
            )

        retrieval_status = retrieval_status.strip().upper()

        # Validate supported retrieval statuses
        supported_retrieval_statuses = {
            "SUCCESS",
            "TIMEOUT",
            "HTTP_ERROR",
            "CONNECTION_ERROR",
            "REQUEST_ERROR",
            "INVALID_RESPONSE",
        }

        if retrieval_status not in supported_retrieval_statuses:
            return self._persist_execution_failure(
                execution=persisted_tool_execution,
                status=ToolExecutionStatus.FAILED,
                error_code="INVALID_TOOL_RESPONSE",
                error_message="Tool returned an unsupported retrieval status.",
            )

        # Map retrieval status to tool execution status

        error_details = tool_response.get("error")
        error_message = None

        if isinstance(error_details, dict):
            message = error_details.get("message")

            if isinstance(message, str) and message.strip():
                error_message = message.strip()

        if retrieval_status == "SUCCESS":
            execution_status = ToolExecutionStatus.SUCCEEDED
            error_code = None
            error_message = None

        elif retrieval_status == "TIMEOUT":
            execution_status = ToolExecutionStatus.TIMED_OUT
            error_code = retrieval_status

            if error_message is None:
                error_message = "Evidence retrieval timed out."

        else:
            execution_status = ToolExecutionStatus.FAILED
            error_code = retrieval_status

            if error_message is None:
                error_message = f"Evidence retrieval failed: {retrieval_status}"

        # 10. Validate and extract source-specific evidence payloads

        payload_type = SOURCE_PAYLOAD_TYPES.get(source)

        if payload_type is None:
            return self._persist_execution_failure(
                execution=persisted_tool_execution,
                status=ToolExecutionStatus.FAILED,
                error_code="UNSUPPORTED_EVIDENCE_SOURCE",
                error_message="Tool returned an unsupported evidence source.",
            )

        evidence_payloads: list[dict[str, Any]] = []

        if execution_status == ToolExecutionStatus.SUCCEEDED:
            # Historical log and Jenkins evidence
            if payload_type == "records":
                records = tool_response.get("records")

                if not isinstance(records, list):
                    return self._persist_execution_failure(
                        execution=persisted_tool_execution,
                        status=ToolExecutionStatus.FAILED,
                        error_code="INVALID_EVIDENCE_RESPONSE",
                        error_message="Expected a list of evidence records.",
                    )

                for index, record in enumerate(records):
                    if not isinstance(record, dict):
                        return self._persist_execution_failure(
                            execution=persisted_tool_execution,
                            status=ToolExecutionStatus.FAILED,
                            error_code="INVALID_EVIDENCE_RESPONSE",
                            error_message=(
                                f"Evidence record at index {index} must be a JSON object."
                            ),
                        )

                    evidence_payloads.append(record)

            # Monitoring evidence
            elif payload_type == "data":
                data = tool_response.get("data")

                if not isinstance(data, dict):
                    return self._persist_execution_failure(
                        execution=persisted_tool_execution,
                        status=ToolExecutionStatus.FAILED,
                        error_code="INVALID_EVIDENCE_RESPONSE",
                        error_message="Expected a dictionary monitoring payload.",
                    )

                evidence_payloads.append(data)

        # 11. construct EvidenceRecord domain objects

        evidence_records: list[EvidenceRecord] = []

        for evidence_payload in evidence_payloads:
            observed_at = self._extract_observed_at(
                source,
                evidence_payload,
            )

            evidence_record = EvidenceRecord(
                evidence_id=uuid4(),
                investigation_id=investigation_id,
                tool_execution_id=persisted_tool_execution.tool_execution_id,
                source=source,
                payload=evidence_payload,
                observed_at=observed_at,
            )

            evidence_records.append(evidence_record)

        # 12. define final ToolExecution details

        completed_at = datetime.now(UTC)

        if persisted_tool_execution.started_at is None:
            raise RuntimeError("Tool execution start timestamp is missing")

        duration_ms = int(
            (completed_at - persisted_tool_execution.started_at).total_seconds() * 1000
        )

        final_execution = persisted_tool_execution.model_copy(
            update={
                "status": execution_status,
                "completed_at": completed_at,
                "duration_ms": duration_ms,
                "result_count": len(evidence_records),
                "error_code": error_code,
                "error_message": error_message,
            }
        )

        # 13. Persist evidence and update ToolExecution atomically

        persisted_evidence_records: list[EvidenceRecord] = []

        try:
            with self._session_factory.begin() as session:
                evidence_repo = EvidenceRepository(session)
                tool_execution_repo = ToolExecutionRepository(session)

                # Persist all evidence records
                for evidence_record in evidence_records:
                    persisted_evidence = evidence_repo.create(evidence_record)
                    persisted_evidence_records.append(persisted_evidence)

                # Update final ToolExecution status
                updated_execution = tool_execution_repo.update(final_execution)

                if updated_execution is None:
                    raise RuntimeError("Failed to update the final tool execution record")

        except (SQLAlchemyError, RuntimeError) as exc:
            return self._persist_execution_failure(
                execution=persisted_tool_execution,
                status=ToolExecutionStatus.FAILED,
                error_code="PERSISTENCE_ERROR",
                error_message="Failed to persist evidence or finalize "
                f"tool execution with execption: {exc}.",
            )

        return updated_execution, persisted_evidence_records
