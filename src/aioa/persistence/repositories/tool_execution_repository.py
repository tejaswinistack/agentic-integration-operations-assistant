from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from aioa.domain.tool_execution import ToolExecution as ToolExecutionEntity
from aioa.persistence.models.tool_execution import ToolExecution as ToolExecutionORM


class ToolExecutionRepository:
    """Handles persistence operations for tool executions."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, tool_execution: ToolExecutionEntity) -> ToolExecutionEntity:
        tool_execution_orm = ToolExecutionORM(
            tool_execution_id=tool_execution.tool_execution_id,
            investigation_id=tool_execution.investigation_id,
            tool_name=tool_execution.tool_name,
            input_parameters=tool_execution.input_parameters,
            request_fingerprint=tool_execution.request_fingerprint,
            retry_of_tool_execution_id=tool_execution.retry_of_tool_execution_id,
            status=tool_execution.status,
            requested_at=tool_execution.requested_at,
            started_at=tool_execution.started_at,
            completed_at=tool_execution.completed_at,
            duration_ms=tool_execution.duration_ms,
            result_count=tool_execution.result_count,
            error_code=tool_execution.error_code,
            error_message=tool_execution.error_message,
        )

        self._session.add(tool_execution_orm)
        self._session.flush()

        return self._to_domain(tool_execution_orm)

    def get_by_id(self, tool_execution_id: UUID) -> ToolExecutionEntity | None:
        tool_execution_orm = self._session.get(ToolExecutionORM, tool_execution_id)

        if tool_execution_orm is None:
            return None

        return self._to_domain(tool_execution_orm)

    def list_by_investigation_id(self, investigation_id: UUID) -> list[ToolExecutionEntity]:
        statement = (
            select(ToolExecutionORM)
            .where(ToolExecutionORM.investigation_id == investigation_id)
            .order_by(
                ToolExecutionORM.requested_at,
                ToolExecutionORM.tool_execution_id,
            )
        )

        executions = self._session.scalars(statement).all()

        return [self._to_domain(execution) for execution in executions]

    def update(self, tool_execution: ToolExecutionEntity) -> ToolExecutionEntity | None:
        tool_execution_orm = self._session.get(ToolExecutionORM, tool_execution.tool_execution_id)

        if tool_execution_orm is None:
            return None

        tool_execution_orm.status = tool_execution.status
        tool_execution_orm.started_at = tool_execution.started_at
        tool_execution_orm.completed_at = tool_execution.completed_at
        tool_execution_orm.duration_ms = tool_execution.duration_ms
        tool_execution_orm.result_count = tool_execution.result_count
        tool_execution_orm.error_code = tool_execution.error_code
        tool_execution_orm.error_message = tool_execution.error_message

        self._session.flush()

        return self._to_domain(tool_execution_orm)

    @staticmethod
    def _to_domain(
        tool_execution_orm: ToolExecutionORM,
    ) -> ToolExecutionEntity:
        return ToolExecutionEntity(
            tool_execution_id=tool_execution_orm.tool_execution_id,
            investigation_id=tool_execution_orm.investigation_id,
            tool_name=tool_execution_orm.tool_name,
            input_parameters=tool_execution_orm.input_parameters,
            request_fingerprint=tool_execution_orm.request_fingerprint,
            retry_of_tool_execution_id=(tool_execution_orm.retry_of_tool_execution_id),
            status=tool_execution_orm.status,
            requested_at=ToolExecutionRepository._normalize_required_timestamp(
                tool_execution_orm.requested_at
            ),
            started_at=ToolExecutionRepository._normalize_timestamp(tool_execution_orm.started_at),
            completed_at=ToolExecutionRepository._normalize_timestamp(
                tool_execution_orm.completed_at
            ),
            duration_ms=tool_execution_orm.duration_ms,
            result_count=tool_execution_orm.result_count,
            error_code=tool_execution_orm.error_code,
            error_message=tool_execution_orm.error_message,
        )

    @staticmethod
    def _normalize_required_timestamp(value: datetime | None) -> datetime:
        if value is None:
            raise ValueError("Required timestamp is missing.")

        if value.tzinfo is None or value.utcoffset() is None:
            return value.replace(tzinfo=UTC)

        return value.astimezone(UTC)

    @staticmethod
    def _normalize_timestamp(value: datetime | None) -> datetime | None:
        if value is None:
            return None

        if value.tzinfo is None or value.utcoffset() is None:
            return value.replace(tzinfo=UTC)

        return value.astimezone(UTC)
