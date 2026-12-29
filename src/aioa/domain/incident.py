# Defines the domain-level incident context used throughout an AIOA investigation.

from typing import TypedDict


class IncidentContext(TypedDict):
    description: str
    source_application: str | None
    reference_id: str | None
    api_name: str | None
    api_endpoint: str | None
    affected_systems: list[str]
