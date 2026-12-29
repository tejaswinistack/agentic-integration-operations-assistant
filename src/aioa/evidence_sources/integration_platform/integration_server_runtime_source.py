import logging
import re
from datetime import datetime
from pathlib import Path

from aioa.evidence_sources.common.log_utils import (
    is_within_time_range,
    iter_log_lines,
    matches_filters,
    parse_log_timestamp,
    validate_time_range,
)

logger = logging.getLogger(__name__)

DEFAULT_LOG_PATH = (
    Path(__file__).resolve().parents[4]
    / "data"
    / "integration_platform"
    / "integration_server_runtime.log"
)

MAX_RESULTS = 500

RUNTIME_LOG_PATTERN = re.compile(
    r"^(?P<timestamp>\d{4}-\d{2}-\d{2}T"
    r"\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z)\s+"
    r"(?P<level>[A-Z]+)\s+"
    r"\[(?P<thread>[^\]]+)\]\s+"
    r"(?P<logger>[\w.$-]+)\s+-\s+"
    r"(?P<message>.*)$"
)

CORRELATION_PATTERN = re.compile(
    r"\b(?P<field>msg_id|business_ref)="
    r"(?P<value>[A-Za-z0-9._:-]+)"
)


def parse_integration_runtime_log_line(line: str) -> dict[str, str]:
    """Parse a Java-style Integration Server runtime log entry."""
    match = RUNTIME_LOG_PATTERN.match(line)

    if match is None:
        raise ValueError("Log entry does not match the Integration Server runtime log format")

    record = {key: value for key, value in match.groupdict().items() if value is not None}

    for correlation_match in CORRELATION_PATTERN.finditer(record["message"]):
        field = correlation_match.group("field")
        value = correlation_match.group("value")

        if field is not None and value is not None:
            record[field] = value

    return record


def search_integration_server_runtime_logs(
    *,
    level: str | None = None,
    thread: str | None = None,
    logger_contains: str | None = None,
    message_contains: str | None = None,
    msg_id: str | None = None,
    business_ref: str | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    limit: int = 100,
    file_path: Path | None = None,
) -> list[dict[str, str]]:
    """
    Search Integration Server runtime logs using optional filters.

    Substring filters are case-sensitive.
    Returns parsed records with their original raw log entries.
    """
    if isinstance(limit, bool) or not 1 <= limit <= MAX_RESULTS:
        raise ValueError(f"limit must be between 1 and {MAX_RESULTS}")

    validate_time_range(start_time, end_time)

    path = file_path if file_path is not None else DEFAULT_LOG_PATH

    filters = {
        "level": level,
        "thread": thread,
        "msg_id": msg_id,
        "business_ref": business_ref,
    }

    results: list[dict[str, str]] = []

    for raw_line in iter_log_lines(path):
        try:
            record = parse_integration_runtime_log_line(raw_line)
            timestamp = parse_log_timestamp(record["timestamp"])

        except (ValueError, KeyError) as exc:
            logger.warning(
                "Skipping malformed Integration Server runtime log record: %s",
                exc,
            )
            continue

        if not matches_filters(record, filters):
            continue

        if logger_contains and logger_contains not in record["logger"]:
            continue

        if message_contains and message_contains not in record["message"]:
            continue

        if not is_within_time_range(
            timestamp,
            start_time,
            end_time,
        ):
            continue

        record["raw"] = raw_line
        results.append(record)

        if len(results) >= limit:
            break

    return results
