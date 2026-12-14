import shlex
from collections.abc import Iterator, Mapping
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

DEFAULT_LOG_TIMEZONE = ZoneInfo("Asia/Kolkata")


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
    """Parse a log timestamp and return a timezone-aware datetime.

    Timestamps containing an explicit timezone retain that timezone.

    Timestamps without timezone information are interpreted using
    DEFAULT_LOG_TIMEZONE (Asia/Kolkata).

    Supported formats include:
        2026-12-14T10:30:01.115+05:30
        2026-12-14 10:30:01,115
    """
    try:
        timestamp = datetime.fromisoformat(value)
    except ValueError:
        try:
            timestamp = datetime.strptime(
                value,
                "%Y-%m-%d %H:%M:%S,%f",
            )
        except ValueError as exc:
            raise ValueError(f"Unsupported log timestamp format: {value}") from exc

    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=DEFAULT_LOG_TIMEZONE)

    return timestamp


def validate_time_range(
    start_time: datetime | None,
    end_time: datetime | None,
) -> None:
    """Validate a time range.

    Both boundaries must have compatible timezone awareness.
    The start time must not be later than the end time.
    """
    if start_time is None or end_time is None:
        return

    start_is_aware = start_time.tzinfo is not None
    end_is_aware = end_time.tzinfo is not None

    if start_is_aware != end_is_aware:
        raise ValueError("Start and end timestamps must have compatible timezone awareness.")

    if start_time > end_time:
        raise ValueError("Start time cannot be later than end time.")


def is_within_time_range(
    timestamp: datetime,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
) -> bool:
    """Check whether a timestamp falls within the supplied time range.

    Timezone awareness must be compatible between the log timestamp
    and each supplied boundary.
    """
    if start_time is not None:
        if (timestamp.tzinfo is None) != (start_time.tzinfo is None):
            raise ValueError(
                "Log timestamp and start time must have compatible timezone awareness."
            )

        if timestamp < start_time:
            return False

    if end_time is not None:
        if (timestamp.tzinfo is None) != (end_time.tzinfo is None):
            raise ValueError("Log timestamp and end time must have compatible timezone awareness.")

        if timestamp > end_time:
            return False

    return True
