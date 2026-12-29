import shlex
from collections.abc import Iterator, Mapping
from datetime import UTC, datetime
from pathlib import Path


def iter_log_lines(file_path: Path) -> Iterator[str]:
    """Yield non-empty log lines from a file."""
    with file_path.open("r", encoding="utf-8") as log_file:
        for line in log_file:
            stripped_line = line.strip()

            if stripped_line:
                yield stripped_line


def parse_key_value_log_line(line: str) -> dict[str, str]:
    """Parse a key-value log line into a dictionary.

    Expected format:
        timestamp key1=value1 key2=value2

    Quoted values containing spaces are supported.
    Duplicate keys and malformed fields raise ValueError.
    """
    try:
        tokens = shlex.split(line)
    except ValueError as exc:
        raise ValueError(f"Unable to parse log line: {line}") from exc

    if not tokens:
        raise ValueError("Cannot parse an empty log line.")

    record: dict[str, str] = {
        "timestamp": tokens[0],
    }

    for token in tokens[1:]:
        if "=" not in token:
            raise ValueError(f"Malformed field '{token}' in log line: {line}")

        key, value = token.split("=", maxsplit=1)

        if not key:
            raise ValueError(f"Empty field name in log line: {line}")

        if key in record:
            raise ValueError(f"Duplicate field '{key}' in log line: {line}")

        record[key] = value

    return record


def matches_filters(
    record: Mapping[str, str],
    filters: Mapping[str, str | None],
) -> bool:
    """Check whether a log record matches the supplied filters.

    Filters with None or empty values are ignored.
    All other filters use exact matching.
    """
    for key, expected_value in filters.items():
        if expected_value is None or not str(expected_value).strip():
            continue

        if record.get(key) != str(expected_value):
            return False

    return True


def parse_log_timestamp(value: str) -> datetime:
    """Parse a log timestamp and return a timezone-aware UTC datetime.

    Timestamps must contain explicit timezone information.

    Supported formats include:
        2026-12-14T05:00:01.115Z
        2026-12-14T05:00:01.115+00:00
    """
    try:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"Unsupported log timestamp format: {value}") from exc

    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("Log timestamp must contain timezone information.")

    return timestamp.astimezone(UTC)


def validate_time_range(
    start_time: datetime | None,
    end_time: datetime | None,
) -> None:
    """Validate a time range using timezone-aware UTC boundaries."""

    for boundary in (start_time, end_time):
        if boundary is None:
            continue

        if boundary.tzinfo is None or boundary.utcoffset() is None:
            raise ValueError("Time range boundaries must be timezone-aware.")

    if start_time is not None and end_time is not None:
        if start_time.astimezone(UTC) > end_time.astimezone(UTC):
            raise ValueError("Start time cannot be later than end time.")


def is_within_time_range(
    timestamp: datetime,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
) -> bool:
    """Check whether a timestamp falls within a UTC time range."""

    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("Log timestamp must be timezone-aware.")

    timestamp_utc = timestamp.astimezone(UTC)

    if start_time is not None:
        if start_time.tzinfo is None or start_time.utcoffset() is None:
            raise ValueError("Start time must be timezone-aware.")

        if timestamp_utc < start_time.astimezone(UTC):
            return False

    if end_time is not None:
        if end_time.tzinfo is None or end_time.utcoffset() is None:
            raise ValueError("End time must be timezone-aware.")

        if timestamp_utc > end_time.astimezone(UTC):
            return False

    return True
