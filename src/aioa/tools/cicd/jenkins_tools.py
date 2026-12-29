import json
from datetime import UTC, datetime

from langchain.tools import tool
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from aioa.evidence_sources.cicd.jenkins_build_source import (
    search_jenkins_build_evidence as retrieve_jenkins_build_evidence,
)


class SearchJenkinsBuildEvidenceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job: str | None = Field(
        default=None,
        description="Filter build evidence by the exact Jenkins job name. "
        "Matching is case-insensitive.",
    )

    build_id: int | None = Field(
        default=None,
        description="Filter build evidence by the exact Jenkins build number.",
    )

    change_id: str | None = Field(
        default=None,
        description="Filter build evidence by the change ID used to correlate "
        "Jenkins console events and deployment audit records. Matching is case-insensitive.",
    )

    status: str | None = Field(
        default=None,
        description=(
            "Filter builds by their final build or deployment status, "
            "such as SUCCESS, FAILURE, ABORTED, or UNSTABLE. "
            "Matching is case-insensitive."
        ),
    )

    environment: str | None = Field(
        default=None,
        description="Filter build evidence by the deployment environment recorded "
        "in the Jenkins audit log, such as prod or staging. Matching is case-insensitive.",
    )

    target_service: str | None = Field(
        default=None,
        description="Filter build evidence by a target service name or partial service name. "
        "Matching is case-insensitive.",
    )

    error_code: str | None = Field(
        default=None,
        description="Filter build evidence by the error code recorded in the deployment audit log. "
        "Matching is case-insensitive.",
    )

    level: str | None = Field(
        default=None,
        description="Filter correlated Jenkins console events by log severity level, "
        "such as INFO, WARN, or ERROR. Matching is case-insensitive.",
    )

    message_contains: str | None = Field(
        default=None,
        description="Filter correlated Jenkins console events "
        "whose message contains the specified text. "
        "Matching is case-insensitive.",
    )

    start_time: AwareDatetime | None = Field(
        default=None,
        description=(
            "Optional timezone-aware UTC timestamp in ISO-8601 format. "
            "Example: 2026-12-14T05:00:00Z."
        ),
    )

    end_time: AwareDatetime | None = Field(
        default=None,
        description=(
            "Optional timezone-aware UTC timestamp in ISO-8601 format. "
            "Example: 2026-12-14T06:00:00Z."
        ),
    )

    limit: int = Field(
        default=20,
        ge=1,
        le=100,
        description="Maximum number of matching Jenkins build records to return. "
        "Must be between 1 and 100.",
    )


@tool(
    "search_jenkins_build_evidence",
    args_schema=SearchJenkinsBuildEvidenceInput,
)
def search_jenkins_build_evidence(
    job: str | None = None,
    build_id: int | None = None,
    change_id: str | None = None,
    status: str | None = None,
    environment: str | None = None,
    target_service: str | None = None,
    error_code: str | None = None,
    level: str | None = None,
    message_contains: str | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    limit: int = 20,
) -> str:
    """Search Jenkins build evidence by correlating console logs
    and deployment audit records.

    Use this tool when investigating deployment failures, build
    outcomes, deployment environments, target services, or
    correlating build activity using a Jenkins change ID.

    Results indicate whether evidence is available from both
    sources or only one source through the correlation_status field.
    """
    records = retrieve_jenkins_build_evidence(
        job=job,
        build_id=build_id,
        change_id=change_id,
        status=status,
        environment=environment,
        target_service=target_service,
        error_code=error_code,
        level=level,
        message_contains=message_contains,
        start_time=start_time,
        end_time=end_time,
        limit=limit,
    )

    return json.dumps(
        {
            "source": "cicd.jenkins_build_evidence",
            "retrieval_status": "SUCCESS",
            "retrieved_at": datetime.now(UTC).isoformat(),
            "count": len(records),
            "records": records,
        },
        ensure_ascii=False,
        default=str,
    )
