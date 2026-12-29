from datetime import UTC
from functools import lru_cache
from types import TracebackType
from typing import Any, Literal
from urllib.parse import unquote, urlsplit

import httpx
from pydantic import AwareDatetime, BaseModel, ValidationError, field_validator

from aioa.config.settings import get_settings

HealthStatus = Literal["UP", "DOWN", "DEGRADED", "UNKNOWN"]


class HealthCheckResult(BaseModel):
    status: HealthStatus
    message: str | None = None


class ApplicationHealthResponse(BaseModel):
    application_id: str
    application_name: str
    application_type: Literal[
        "API_GATEWAY",
        "INTEGRATION_SERVER",
        "BACKEND_APPLICATION",
    ]
    environment: str
    status: HealthStatus
    checks: dict[str, HealthCheckResult]
    observed_at: AwareDatetime

    @field_validator("observed_at")
    @classmethod
    def normalize_observed_at(cls, value: AwareDatetime) -> AwareDatetime:
        return value.astimezone(UTC)


class ComponentHealthResponse(BaseModel):
    component_id: str
    component_name: str
    component_type: Literal[
        "DATABASE_CONNECTION",
        "MQ_CONNECTION_ALIAS",
        "PUBSUB_TRIGGER",
    ]
    environment: str
    application_id: str
    status: HealthStatus
    checks: dict[str, HealthCheckResult]
    details: dict[str, Any]
    observed_at: AwareDatetime

    @field_validator("observed_at")
    @classmethod
    def normalize_observed_at(cls, value: AwareDatetime) -> AwareDatetime:
        return value.astimezone(UTC)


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

        # Validate response structure and schema
        if not isinstance(payload, dict):
            raise MonitoringClientError(
                retrieval_status="INVALID_RESPONSE",
                message="Monitoring API response must be a JSON object.",
                status_code=response.status_code,
            )

        try:
            if path.startswith("/api/v1/applications/"):
                ApplicationHealthResponse.model_validate(payload)

            elif path.startswith("/api/v1/components/"):
                ComponentHealthResponse.model_validate(payload)

            else:
                raise ValueError("Unsupported monitoring API response path.")

        except ValidationError as exc:
            raise MonitoringClientError(
                retrieval_status="INVALID_RESPONSE",
                message="Monitoring API returned a response that violates its schema.",
                status_code=response.status_code,
            ) from exc

        return payload


@lru_cache(maxsize=1)
def get_monitoring_client() -> MonitoringClient:
    return MonitoringClient()
