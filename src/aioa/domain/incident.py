# Defines the domain-level incident context used throughout an AIOA investigation.

from typing import TypedDict


class IncidentContext(TypedDict):
    title: str | None
    description: str
    source_application: str | None
    reference_id: str | None
    api_name: str | None
    api_endpoint: str | None
    environment: str | None
    affected_systems: list[str]
    correlation_ids: list[str]
    time_window_start: str | None
    time_window_end: str | None
