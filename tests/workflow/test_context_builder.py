
import json
from datetime import UTC, datetime
from typing import cast
from uuid import uuid4

import pytest

from aioa.domain.incident import IncidentContext
from aioa.workflow.context_builder import (
    _serialize_evidence_summary,
    build_investigation_context,
)
from aioa.workflow.state import EvidenceSummary, InvestigationState


@pytest.mark.parametrize(
    "observed_at",
    [
        datetime(2026, 12, 23, 10, 30, tzinfo=UTC),
        None,
    ],
)
def test_serialize_evidence_summary(observed_at: datetime | None) -> None:
    evidence: EvidenceSummary = {
        "evidence_id": uuid4(),
        "source": "api_gateway",
        "observed_at": observed_at,
        "summary": "Gateway returned HTTP 504.",
        "correlation_ids": {"request_id": "REQ-123"},
    }

    result = _serialize_evidence_summary(evidence)

    assert result["evidence_id"] == str(evidence["evidence_id"])
    assert result["observed_at"] == (
        observed_at.isoformat() if observed_at is not None else None
    )
    assert result["source"] == evidence["source"]
    assert result["summary"] == evidence["summary"]
    assert result["correlation_ids"] == evidence["correlation_ids"]


def test_build_investigation_context_returns_valid_json() -> None:
    incident_context: IncidentContext = {
        "title": "Orders API timeout",
        "description": "Intermittent HTTP 504 responses.",
        "source_application": "Orders API",
        "reference_id": None,
        "api_name": "CreateOrder",
        "api_endpoint": "/api/orders",
        "environment": "production",
        "affected_systems": ["API Gateway", "Integration Server"],
        "correlation_ids": ["REQ-123"],
        "time_window_start": None,
        "time_window_end": None,
    }

    evidence: EvidenceSummary = {
        "evidence_id": uuid4(),
        "source": "api_gateway",
        "observed_at": datetime(2026, 12, 23, 10, 30, tzinfo=UTC),
        "summary": "Gateway returned HTTP 504.",
        "correlation_ids": {"request_id": "REQ-123"},
    }

    state = cast(
        InvestigationState,
        {
            "investigation_id": uuid4(),
            "incident_context": incident_context,
            "evidence_context": [evidence],
            "hypotheses": [],
            "hypothesis_evidence_link": [],
            "investigation_gaps": ["Downstream response time unknown"],
            "recent_tool_executions": [],
            "iteration_count": 1,
        },
    )

    result = build_investigation_context(state)

    # Verify the result is valid JSON.
    parsed_result = json.loads(result)

    # Verify incident context serialization.
    assert parsed_result["incident_context"]["title"] == "Orders API timeout"
    assert parsed_result["incident_context"]["description"] == (
        "Intermittent HTTP 504 responses."
    )
    assert "reference_id" not in parsed_result["incident_context"]
    assert "time_window_start" not in parsed_result["incident_context"]
    assert "time_window_end" not in parsed_result["incident_context"]

    # Verify evidence context serialization.
    assert len(parsed_result["evidence_context"]) == 1
    assert parsed_result["evidence_context"][0]["evidence_id"] == str(
        evidence["evidence_id"]
    )

    # Verify remaining investigation context.
    assert parsed_result["hypotheses"] == []
    assert parsed_result["hypothesis_evidence_link"] == []
    assert parsed_result["investigation_gaps"] == [
        "Downstream response time unknown"
    ]
    assert parsed_result["recent_tool_executions"] == []