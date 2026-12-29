import json
from datetime import UTC, datetime
from typing import cast
from uuid import uuid4

import pytest

from aioa.domain.incident import IncidentContext
from aioa.llm.reasoning.model_input_context import (
    _serialize_evidence_summary,
    build_investigation_context,
)
from aioa.workflow.investigation_state import EvidenceSummary, InvestigationState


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
    assert result["observed_at"] == (observed_at.isoformat() if observed_at is not None else None)
    assert result["source"] == evidence["source"]
    assert result["summary"] == evidence["summary"]
    assert result["correlation_ids"] == evidence["correlation_ids"]


@pytest.mark.parametrize(
    ("reference_id", "expected_reference_id"),
    [
        (None, None),
        ("PAY-109", "PAY-109"),
    ],
)
def test_build_investigation_context_returns_valid_json(
    reference_id: str | None,
    expected_reference_id: str | None,
) -> None:
    incident_context: IncidentContext = {
        "description": "Intermittent HTTP 504 responses.",
        "source_application": "Orders API",
        "reference_id": reference_id,
        "api_name": "CreateOrder",
        "api_endpoint": "/api/orders",
        "affected_systems": ["API Gateway", "Integration Server"],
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
    parsed_result = json.loads(result)

    incident_result = parsed_result["incident_context"]

    assert incident_result["description"] == "Intermittent HTTP 504 responses."
    assert incident_result["source_application"] == "Orders API"
    assert incident_result["api_name"] == "CreateOrder"
    assert incident_result["api_endpoint"] == "/api/orders"
    assert incident_result["affected_systems"] == [
        "API Gateway",
        "Integration Server",
    ]

    if expected_reference_id is None:
        assert "reference_id" not in incident_result
    else:
        assert incident_result["reference_id"] == expected_reference_id

    assert len(parsed_result["evidence_context"]) == 1

    evidence_result = parsed_result["evidence_context"][0]

    assert evidence_result["evidence_id"] == str(evidence["evidence_id"])
    assert evidence_result["correlation_ids"] == {
        "request_id": "REQ-123",
    }

    assert parsed_result["hypotheses"] == []
    assert parsed_result["hypothesis_evidence_link"] == []
    assert parsed_result["investigation_gaps"] == ["Downstream response time unknown"]
    assert parsed_result["recent_tool_executions"] == []
