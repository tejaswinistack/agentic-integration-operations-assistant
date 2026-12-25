from functools import lru_cache
from types import TracebackType
from typing import Any
from urllib.parse import unquote, urlsplit

import httpx

from aioa.config.settings import get_settings


class MonitoringClientError(RuntimeError):
    """Error raised when monitoring evidence cannot be retrieved."""

    def __init__(
        self,
        retrieval_status: str,
        message: str,
        status_code: int | None = None,
    ):
        super().__init__(message)
        self.retrieval_status = retrieval_status
        self.status_code = status_code


class MonitoringClient:
    """HTTP client for retrieving read-only evidence from the Monitoring API."""

    def __init__(self) -> None:
        settings = get_settings()

        base_url = str(settings.monitoring_api_base_url).rstrip("/")
        timeout = settings.monitoring_timeout_seconds

        self._client = httpx.Client(
            base_url=base_url,
            timeout=timeout,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> MonitoringClient:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def get_json(
        self,
        path: str,
        params: dict[str, str] | None = None,
    ) -> dict[str, Any]:

        # validate request path
        parsed_path = urlsplit(path)
        decoded_path = unquote(parsed_path.path)

        if (
            parsed_path.scheme
            or parsed_path.netloc
            or parsed_path.query
            or parsed_path.fragment
            or not parsed_path.path.startswith("/api/v1/")
            or any(segment in {".", ".."} for segment in decoded_path.split("/"))
        ):
            raise ValueError("Invalid monitoring API path.")

        # Execute HTTP request and validate HTTP status
        try:
            response = self._client.get(path, params=params)
            response.raise_for_status()

        except httpx.TimeoutException as exc:
            raise MonitoringClientError(
                retrieval_status="TIMEOUT",
                message="Monitoring API request timed out.",
            ) from exc

        except httpx.HTTPStatusError as exc:
            raise MonitoringClientError(
                retrieval_status="HTTP_ERROR",
                message=f"Monitoring API returned HTTP {exc.response.status_code}.",
                status_code=exc.response.status_code,
            ) from exc

        except httpx.ConnectError as exc:
            raise MonitoringClientError(
                retrieval_status="CONNECTION_ERROR",
                message="Unable to establish connection with the monitoring API.",
            ) from exc

        except httpx.RequestError as exc:
            raise MonitoringClientError(
                retrieval_status="REQUEST_ERROR",
                message="An error occurred while communicating with the monitoring API.",
            ) from exc

        # Extract JSON response
        try:
            payload = response.json()

        except ValueError as exc:
            raise MonitoringClientError(
                retrieval_status="INVALID_RESPONSE",
                message="Monitoring API returned invalid JSON.",
                status_code=response.status_code,
            ) from exc

        # Validate response structure
        if not isinstance(payload, dict):
            raise MonitoringClientError(
                retrieval_status="INVALID_RESPONSE",
                message="Monitoring API response must be a JSON object.",
                status_code=response.status_code,
            )

        return payload


@lru_cache(maxsize=1)
def get_monitoring_client() -> MonitoringClient:
    return MonitoringClient()
