import re
from datetime import datetime
from pathlib import Path
from typing import Any

from aioa.evidence_sources.common.log_utils import (
    is_within_time_range,
    iter_log_lines,
    parse_key_value_log_line,
    parse_log_timestamp,
    validate_time_range,
)

DATA_DIR = Path(__file__).resolve().parents[4] / "data" / "cicd"

CONSOLE_LOG_PATH = DATA_DIR / "jenkins_console.log"
AUDIT_LOG_PATH = DATA_DIR / "jenkins_audit.log"

CONSOLE_PATTERN = re.compile(
    r"^(?P<timestamp>\d{4}-\d{2}-\d{2}T"
    r"\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z)\s+"
    r"(?P<level>[A-Z]+)\s+"
    r"\[(?P<executor>[^\]]+)\]\s+"
    r"(?P<logger>\S+)\s+-\s+"
    r"(?P<message>.*)$"
)

CHANGE_ID_PATTERN = re.compile(r"\[change_id=(?P<change_id>[^\]]+)\]")

START_PATTERN = re.compile(r"Started job '(?P<job>[^']+)' #(?P<build_id>\d+)")

FINISH_PATTERN = re.compile(
    r"Finished: (?P<status>[A-Z]+) "
    r"for '(?P<job>[^']+)' #(?P<build_id>\d+)"
)


def parse_jenkins_console_line(line: str) -> dict[str, Any]:
    """Parse one Jenkins console event."""
    match = CONSOLE_PATTERN.fullmatch(line.strip())

    if not match:
        raise ValueError(f"Invalid Jenkins console line: {line}")

    event = match.groupdict()
    message = event["message"]

    change_match = CHANGE_ID_PATTERN.search(message)
    change_id = change_match.group("change_id") if change_match else None

    if change_match:
        message = (message[: change_match.start()] + message[change_match.end() :]).strip()

    event_result: dict[str, Any] = {
        "timestamp": parse_log_timestamp(event["timestamp"]),
        "level": event["level"],
        "executor": event["executor"],
        "logger": event["logger"],
        "message": message,
        "change_id": change_id,
        "event_type": "LOG",
        "job": None,
        "build_id": None,
        "status": None,
    }

    start_match = START_PATTERN.search(message)
    finish_match = FINISH_PATTERN.search(message)

    if start_match:
        event_result.update(
            {
                "event_type": "BUILD_STARTED",
                "job": start_match.group("job"),
                "build_id": int(start_match.group("build_id")),
            }
        )

    elif finish_match:
        event_result.update(
            {
                "event_type": "BUILD_FINISHED",
                "job": finish_match.group("job"),
                "build_id": int(finish_match.group("build_id")),
                "status": finish_match.group("status"),
            }
        )

    return event_result


def parse_jenkins_audit_record(line: str) -> dict[str, Any]:
    """Parse one Jenkins deployment audit record."""
    raw_record = parse_key_value_log_line(line)

    required_fields = {"timestamp", "job", "build", "change_id", "status"}
    missing_fields = required_fields - raw_record.keys()

    if missing_fields:
        raise ValueError(f"Missing Jenkins audit fields: {sorted(missing_fields)}")

    record: dict[str, Any] = dict(raw_record)

    record["timestamp"] = parse_log_timestamp(raw_record["timestamp"])

    try:
        record["build_id"] = int(record.pop("build"))
    except ValueError as exc:
        raise ValueError(f"Invalid Jenkins build ID: {raw_record['build']}") from exc

    if "duration_ms" in record:
        try:
            record["duration_ms"] = int(record["duration_ms"])
        except ValueError as exc:
            raise ValueError(f"Invalid Jenkins duration: {record['duration_ms']}") from exc

    for field in ("rollback_available", "rollback_attempted"):
        if field in record:
            value = record[field].lower()

            if value not in {"true", "false"}:
                raise ValueError(f"Invalid boolean value: {field}={value}")

            record[field] = value == "true"

    return record


def _correlate_build_evidence(
    audit_records: list[dict[str, Any]],
    console_events: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Combine console events and audit records by Jenkins build."""
    builds: dict[tuple[str, int], dict[str, Any]] = {}
    change_ids: dict[str, tuple[str, int]] = {}

    # Create build records from audit evidence.
    for audit in audit_records:
        key = (audit["job"], audit["build_id"])
        change_id = audit["change_id"]

        if key in builds:
            raise ValueError(f"Duplicate Jenkins build: {key}")

        if change_id in change_ids:
            raise ValueError(f"Duplicate Jenkins change ID: {change_id}")

        change_ids[change_id] = key

        builds[key] = {
            "job": audit["job"],
            "build_id": audit["build_id"],
            "change_id": change_id,
            "status": audit["status"],
            "audit_record": audit,
            "console_events": [],
            "correlation_status": "AUDIT_ONLY",
        }

    # Identify builds from console start and finish events.
    for event in console_events:
        if event["change_id"] and event["job"] and event["build_id"]:
            key = (event["job"], event["build_id"])
            change_id = event["change_id"]

            existing_key = change_ids.get(change_id)

            if existing_key is not None and existing_key != key:
                raise ValueError(f"Conflicting build identity for change ID {change_id}")

            change_ids[change_id] = key

    # Attach console events to the corresponding build.
    for event in console_events:
        change_id = event["change_id"]

        if not change_id or change_id not in change_ids:
            raise ValueError(
                "Cannot correlate Jenkins console event. "
                "A valid change_id or build identity is required."
            )

        key = change_ids[change_id]

        if event["job"] and event["build_id"]:
            if (event["job"], event["build_id"]) != key:
                raise ValueError(f"Build identity mismatch for change ID {change_id}")

        if key not in builds:
            job, build_id = key
            builds[key] = {
                "job": job,
                "build_id": build_id,
                "change_id": change_id,
                "status": None,
                "audit_record": None,
                "console_events": [],
                "correlation_status": "CONSOLE_ONLY",
            }

        build = builds[key]

        if event["change_id"] != build["change_id"]:
            raise ValueError(f"Change ID mismatch for build {key}")

        if event["event_type"] == "BUILD_FINISHED":
            console_status = event["status"]

            if build["status"] and build["status"] != console_status:
                raise ValueError(f"Build status mismatch for {key}")

            build["status"] = console_status

        build["console_events"].append(event)

    # Mark records represented in both evidence sources.
    for build in builds.values():
        if build["audit_record"] and build["console_events"]:
            build["correlation_status"] = "MATCHED"

        build["console_events"].sort(key=lambda event: event["timestamp"])

    return list(builds.values())


def _matches(
    value: Any,
    expected: str | None,
    contains: bool = False,
) -> bool:
    """Apply a case-insensitive exact or partial match."""
    if expected is None:
        return True

    if value is None:
        return False

    actual = str(value).casefold()
    expected = expected.casefold()

    return expected in actual if contains else actual == expected


def search_jenkins_build_evidence(
    *,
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
    limit: int = 100,
    console_log_path: Path = CONSOLE_LOG_PATH,
    audit_log_path: Path = AUDIT_LOG_PATH,
) -> list[dict[str, Any]]:
    """Search and correlate Jenkins deployment evidence."""
    validate_time_range(start_time, end_time)

    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise ValueError("Limit must be an integer between 1 and 500.")

    audit_records = [parse_jenkins_audit_record(line) for line in iter_log_lines(audit_log_path)]

    console_events = [parse_jenkins_console_line(line) for line in iter_log_lines(console_log_path)]

    builds = _correlate_build_evidence(audit_records, console_events)

    results = []

    for build in builds:
        audit = build["audit_record"] or {}

        if not _matches(build["job"], job):
            continue

        if build_id is not None and build["build_id"] != build_id:
            continue

        if not _matches(build["change_id"], change_id):
            continue

        if not _matches(build["status"], status):
            continue

        if not _matches(audit.get("env"), environment):
            continue

        if not _matches(audit.get("target_service"), target_service, contains=True):
            continue

        if not _matches(audit.get("error_code"), error_code):
            continue

        matching_events = [
            event
            for event in build["console_events"]
            if _matches(event["level"], level)
            and _matches(event["message"], message_contains, contains=True)
            and is_within_time_range(event["timestamp"], start_time, end_time)
        ]

        has_event_filter = level is not None or message_contains is not None

        if has_event_filter and not matching_events:
            continue

        audit_in_range = bool(audit) and is_within_time_range(
            audit["timestamp"], start_time, end_time
        )

        has_time_filter = start_time is not None or end_time is not None

        if has_time_filter and not matching_events and not audit_in_range:
            continue

        result = dict(build)
        result["console_events"] = matching_events
        results.append(result)

    results.sort(
        key=lambda build: (
            build["audit_record"]["timestamp"]
            if build["audit_record"]
            else build["console_events"][0]["timestamp"]
        )
    )

    return results[-limit:]
