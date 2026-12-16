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

DEFAULT_LOG_PATH = (
    Path(__file__).resolve().parents[4] / "data" / "api_gateway" / "gateway_policy_security.log"
)

MAX_RESULTS = 500


def search_gateway_policy_logs(
    *,
    msg_id: str | None = None,
    business_ref: str | None = None,
    application_name: str | None = None,
    policy_type: str | None = None,
    policy_name: str | None = None,
    outcome: str | None = None,
    error_code: str | None = None,
    client_ip: str | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    limit: int = 100,
    file_path: Path | None = None,
) -> list[dict[str, str]]:
    """
    Search API Gateway policy and security logs.

    Returns parsed policy records with their original raw log entries.
    """
    if isinstance(limit, bool) or not 1 <= limit <= MAX_RESULTS:
        raise ValueError(f"limit must be between 1 and {MAX_RESULTS}")

    validate_time_range(start_time, end_time)

    path = file_path if file_path is not None else DEFAULT_LOG_PATH

    filters = {
        "msg_id": msg_id,
        "business_ref": business_ref,
        "app": application_name,
        "policy_type": policy_type,
        "policy_name": policy_name,
        "outcome": outcome,
        "error_code": error_code,
        "client_ip": client_ip,
    }

    results: list[dict[str, str]] = []

    for raw_line in iter_log_lines(path):
        try:
            record = parse_key_value_log_line(raw_line)
            timestamp = parse_log_timestamp(record["timestamp"])
        except (ValueError, KeyError) as exc:
            logger.warning(
                "Skipping malformed policy log record: %s",
                exc,
            )
            continue

        if not matches_filters(record, filters):
            continue

        if not is_within_time_range(timestamp, start_time, end_time):
            continue

        record["raw"] = raw_line
        results.append(record)

        if len(results) >= limit:
            break

    return results
