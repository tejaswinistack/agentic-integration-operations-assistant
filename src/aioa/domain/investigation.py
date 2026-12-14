# pydantic model defining the input parameters for investigating an api/integration error

from pydantic import BaseModel, ConfigDict, field_validator


class InvestigationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Mandatory field
    error_details: str

    # Optional fields
    source_application: str | None = None
    reference_id: str | None = None
    api_name: str | None = None
    api_endpoint: str | None = None

    # define validator for error_details field | Must not be empty or whitespace-only
    @field_validator("error_details")
    @classmethod
    def validate_error_details(cls, value: str) -> str:

        if not value.strip():
            raise ValueError("Error details can't be empty")
        else:
            return value  # retain the original version without striping

    # define validator for optional fields | Trim surrounding whitespace and if empty becomes None
    @field_validator("source_application", "reference_id", "api_name", "api_endpoint")
    @classmethod
    def validate_optional_fields(cls, value: str | None) -> str | None:

        if value is None:
            return None

        normalized_value = value.strip()

        if normalized_value == "":
            return None
        else:
            return normalized_value
