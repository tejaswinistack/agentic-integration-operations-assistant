import pytest
from pydantic import ValidationError

from aioa.application.commands.create_investigation import CreateInvestigationCommand


# test case 1 : with only error_details field
def test_request_with_only_error_details() -> None:

    # define a sample test data with only mandatory field detail
    test_investigation_request = {
        "error_details": """Payment API failed.
        Connection timeout after 30 sec"""
    }

    # invoke the pydantic method
    response = CreateInvestigationCommand.model_validate(test_investigation_request)

    # verify the results
    assert response.error_details == test_investigation_request["error_details"]
    assert response.source_application is None
    assert response.reference_id is None
    assert response.api_name is None
    assert response.api_endpoint is None


# test case 2 : with error_details and optional fields
def test_request_with_all_fields() -> None:

    # define sample test data with all fields
    test_investigation_request = {
        "error_details": "Payment API failed with connection timeout error",
        "source_application": "ECom",
        "reference_id": "PAY_001",
        "api_name": "Payment API",
        "api_endpoint": "/getPaymentDetails",
    }

    # invoke the pydantic method
    response = CreateInvestigationCommand.model_validate(test_investigation_request)

    # verify the results
    assert response.error_details == test_investigation_request["error_details"]
    assert response.source_application == test_investigation_request["source_application"]
    assert response.reference_id == test_investigation_request["reference_id"]
    assert response.api_name == test_investigation_request["api_name"]
    assert response.api_endpoint == test_investigation_request["api_endpoint"]


# test case 3 : with empty error_details field
def test_request_rejects_empty_error_details() -> None:

    # define sample test data
    test_investigation_request = {"error_details": ""}

    with pytest.raises(ValidationError):
        # invoke the pydantic method
        CreateInvestigationCommand.model_validate(test_investigation_request)


# test case 4 : with whitespace for error_details field
def test_request_rejects_whitespace_only_error_details() -> None:

    # define sample test data
    test_investigation_request = {"error_details": "    "}

    with pytest.raises(ValidationError):
        # invoke the pydantic method
        CreateInvestigationCommand.model_validate(test_investigation_request)


# test case 5 : normalize optional fields
def test_request_normalizes_optional_fields() -> None:

    # define sample test data with all fields
    test_investigation_request = {
        "error_details": "  Payment API failed with connection timeout error",
        "source_application": " ECom    ",
        "reference_id": "   ",
        "api_name": "Payment API    ",
        "api_endpoint": "/getPaymentDetails",
    }

    # invoke the pydantic method
    response = CreateInvestigationCommand.model_validate(test_investigation_request)

    # verify the results
    assert response.error_details == test_investigation_request["error_details"]
    assert response.source_application == "ECom"
    assert response.reference_id is None
    assert response.api_name == "Payment API"
    assert response.api_endpoint == "/getPaymentDetails"


# test case 6 : reject unexpected fields
def test_request_rejects_unexpected_fields() -> None:

    # define sample test data
    test_investigation_request = {
        "error_details": "Payment API failed with connection timeout error",
        "severity": "High",
    }

    with pytest.raises(ValidationError):
        # invoke the pydantic method
        CreateInvestigationCommand.model_validate(test_investigation_request)
