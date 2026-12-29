from typing import Any

from aioa.domain.evidence import EvidenceRecord
from aioa.workflow.investigation_state import EvidenceSummary


def _format_fields(payload: dict[str, Any], fields: list[str]) -> str:
    return ", ".join(
        f"{field}={payload[field]}" for field in fields if payload.get(field) not in (None, "")
    )


def _format_checks(checks: dict[str, Any]) -> str:
    return "; ".join(
        f"{name}: {details.get('status', 'UNKNOWN')} ({details.get('message', '')})"
        if isinstance(details, dict)
        else f"{name}: {details}"
        for name, details in checks.items()
    )


def _build_summary(source: str, payload: dict[str, Any]) -> str:

    if source == "api_gateway.transaction_logs":
        return _format_fields(
            payload,
            [
                "proxy",
                "rev",
                "env",
                "mp",
                "target",
                "app",
                "method",
                "uri",
                "status",
                "target_status",
                "proxy_latency_ms",
                "target_latency_ms",
                "total_ms",
                "fault",
                "warning",
            ],
        )

    if source in {
        "api_gateway.runtime_logs",
        "integration_platform.runtime_logs",
    }:
        return _format_fields(
            payload,
            ["level", "thread", "logger", "message"],
        )

    if source == "api_gateway.policy_logs":
        return _format_fields(
            payload,
            [
                "policy_type",
                "policy_name",
                "app",
                "outcome",
                "env",
                "client_ip",
                "detail",
                "error_code",
                "allowed",
                "used",
                "remaining",
                "interval",
            ],
        )

    if source == "integration_platform.application_logs":
        return _format_fields(
            payload,
            [
                "app",
                "service",
                "env",
                "host",
                "stage",
                "status",
                "service_result_status",
                "backend_system",
                "backend_target",
                "backend_status",
                "backend_latency_ms",
                "is_duration_ms",
                "error_code",
                "error_msg",
            ],
        )

    if source == "cicd.jenkins_build_evidence":
        audit = payload.get("audit_record") or {}
        audit_summary = _format_fields(
            audit,
            [
                "job",
                "build_id",
                "change_id",
                "env",
                "status",
                "target_proxy",
                "target_service",
                "new_artifact",
                "duration_ms",
                "rollback_status",
                "error_code",
                "summary",
            ],
        )

        events = payload.get("console_events") or []
        event_summaries = [
            _format_fields(
                event,
                ["timestamp", "level", "event_type", "message"],
            )
            for event in events
            if isinstance(event, dict)
        ]

        return (
            f"Build: {audit_summary}; "
            f"Correlation: {payload.get('correlation_status', 'UNKNOWN')}; "
            f"Console events: {' | '.join(event_summaries)}"
        )

    if source == "monitoring.application_health":
        return (
            _format_fields(
                payload,
                ["application_name", "application_type", "environment", "status"],
            )
            + f"; Checks: {_format_checks(payload.get('checks', {}))}"
        )

    if source == "monitoring.component_health":
        return (
            _format_fields(
                payload,
                [
                    "component_name",
                    "component_type",
                    "environment",
                    "application_id",
                    "status",
                ],
            )
            + f"; Checks: {_format_checks(payload.get('checks', {}))}"
            + f"; Details: {
                _format_fields(payload.get('details', {}), list(payload.get('details', {})))
            }"
        )

    return "Unsupported evidence source"


def build_evidence_summary(evidence: EvidenceRecord) -> EvidenceSummary:
    payload = evidence.payload

    correlation_ids = {
        key: str(payload[key])
        for key in ("msg_id", "business_ref", "change_id")
        if payload.get(key) not in (None, "")
    }

    return {
        "evidence_id": evidence.evidence_id,
        "source": evidence.source,
        "observed_at": evidence.observed_at,
        "summary": _build_summary(evidence.source, payload),
        "correlation_ids": correlation_ids,
    }
