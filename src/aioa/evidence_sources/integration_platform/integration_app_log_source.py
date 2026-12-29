import logging
from datetime import datetime
from pathlib import Path

from aioa.evidence_sources.common.log_utils import (
    is_within_time_range,
    iter_log_lines,
    matches_filters,
    parse_key_value_log_line,
    parse_log_timestamp,
    validate_time_range,
)

logger = logging.getLogger(__name__)
MAX_RESULTS = 500

DEFAULT_LOG_PATH = (
    Path(__file__).resolve().parents[4]
    / "data"
    / "integration_platform"
    / "integration_app_splunk.log"
)


def search_integration_app_logs(
    msg_id: str | None = None,
    business_ref: str | None = None,
    host: str | None = None,
    application_name: str | None = None,
    service: str | None = None,
    stage: str | None = None,
    status: str | None = None,
    service_result_status: str | None = None,
    backend_system: str | None = None,
    backend_status: str | None = None,
    error_code: str | None = None,
    client_ip: str | None = None,
    error_msg_contains: str | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    limit: int = 100,
    file_path: Path | None = None,
) -> list[dict[str, str]]:
    """Search Integration Server application/service execution logs.

    Supports exact-match filtering on structured log fields,
    substring filtering on error messages, and timestamp filtering.

    Malformed records are skipped and logged.
    Returns matching records in their original log-file order.
    """
    if isinstance(limit, bool) or not 1 <= limit <= MAX_RESULTS:
        raise ValueError(f"limit must be between 1 and {MAX_RESULTS}")

    validate_time_range(start_time, end_time)

    selected_file = file_path or DEFAULT_LOG_PATH

    filters = {
        "msg_id": msg_id,
        "business_ref": business_ref,
        "host": host,
        "app": application_name,
        "service": service,
        "stage": stage,
        "status": status,
        "service_result_status": service_result_status,
        "backend_system": backend_system,
        "backend_status": backend_status,
        "error_code": error_code,
        "client_ip": client_ip,
    }

    matching_records: list[dict[str, str]] = []

    for line in iter_log_lines(selected_file):
        try:
            record = parse_key_value_log_line(line)
            timestamp = parse_log_timestamp(record["timestamp"])

        except (ValueError, KeyError) as exc:
            logger.warning(
                "Skipping malformed Integration application log record: %s",
                exc,
            )
            continue

        if not matches_filters(record, filters):
            continue

        if error_msg_contains:
            error_message = record.get("error_msg", "")

            if error_msg_contains.casefold() not in error_message.casefold():
                continue

        if not is_within_time_range(
            timestamp,
            start_time,
            end_time,
        ):
            continue

        record["raw"] = line
        matching_records.append(record)

        if len(matching_records) >= limit:
            break

    return matching_records
