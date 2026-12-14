import shlex
from collections.abc import Iterator, Mapping
from datetime import datetime
from pathlib import Path


def iter_log_lines(file_path: Path) -> Iterator[str]:
    """Yield non-empty log lines without loading the entire file."""
    with file_path.open("r", encoding="utf-8") as log_file:
        for line in log_file:
            line = line.rstrip("\r\n")

            if line.strip():
                yield line


def parse_key_value_log_line(line: str) -> dict[str, str]:
    """Parse a timestamp-prefixed key-value log entry."""
    try:
        tokens = shlex.split(line, posix=True)
    except ValueError as exc:
        raise ValueError(f"Invalid log entry quoting: {exc}") from exc

    if len(tokens) < 2:
        raise ValueError("Log entry must contain a timestamp and key-value fields")

    record: dict[str, str] = {"timestamp": tokens[0]}

    for token in tokens[1:]:
        key, separator, value = token.partition("=")

        if not separator or not key:
            raise ValueError(f"Invalid key-value field: {token!r}")

        if key in record:
            raise ValueError(f"Duplicate log field: {key!r}")

        record[key] = value

    return record


def matches_filters(
    record: Mapping[str, str],
    filters: Mapping[str, str | None],
) -> bool:
    """Return True when all active exact-match filters match."""
    for field, expected_value in filters.items():
        if expected_value is None or not expected_value.strip():
            continue

        if record.get(field) != expected_value.strip():
            return False

    return True


def parse_log_timestamp(value: str) -> datetime:
    """Parse ISO-8601 or Java-style timestamps."""
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        try:
            return datetime.strptime(value, "%Y-%m-%d %H:%M:%S,%f")
        except ValueError as exc:
            raise ValueError(f"Unsupported log timestamp: {value}") from exc


def validate_time_range(
    start_time: datetime | None,
    end_time: datetime | None,
) -> None:
    """Validate the requested time range."""
    if start_time is None or end_time is None:
        return

    start_aware = start_time.utcoffset() is not None
    end_aware = end_time.utcoffset() is not None

    if start_aware != end_aware:
        raise ValueError("Start and end times must have compatible timezone awareness")

    if start_time > end_time:
        raise ValueError("start_time cannot be later than end_time")


def is_within_time_range(
    timestamp: datetime,
    start_time: datetime | None,
    end_time: datetime | None,
) -> bool:
    """Check whether a timestamp falls within the requested time range."""
    timestamp_aware = timestamp.utcoffset() is not None

    for boundary in (start_time, end_time):
        if boundary is not None:
            boundary_aware = boundary.utcoffset() is not None

            if timestamp_aware != boundary_aware:
                raise ValueError(
                    "Log timestamp and query time must have compatible timezone awareness"
                )

    if start_time is not None and timestamp < start_time:
        return False

    if end_time is not None and timestamp > end_time:
        return False

    return True
