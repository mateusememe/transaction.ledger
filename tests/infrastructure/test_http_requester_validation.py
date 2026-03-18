import httpx
import pytest
from httpx import Request

from src.infrastructure.adapters.http_requester_validation import (
    ExternalServiceUnavailableException,
    HttpRequesterValidationAdapter,
)

@pytest.fixture
def mock_httpx_client(mocker):
    # Mocking httpx.Client context manager
    mock_client_instance = mocker.Mock()
    mock_client_class = mocker.patch("src.infrastructure.adapters.http_requester_validation.httpx.Client")
    mock_client_class.return_value.__enter__.return_value = mock_client_instance
    return mock_client_instance


def test_validation_successful(mock_httpx_client):
    adapter = HttpRequesterValidationAdapter("http://fake-url")
    # Simulate a successful HTTP 200 response
    mock_response = httpx.Response(200, request=Request("GET", "http://fake-url/validate/req-123"))
    mock_httpx_client.get.return_value = mock_response

    result = adapter.validate_requester("req-123")

    assert result is True
    # Verify the endpoint was called exactly once
    mock_httpx_client.get.assert_called_once_with("http://fake-url/validate/req-123")


def test_validation_retries_and_circuit_breaks_on_500(mock_httpx_client):
    adapter = HttpRequesterValidationAdapter("http://fake-url")
    
    # Simulate internal server error 500
    mock_response = httpx.Response(500, request=Request("GET", "http://fake-url/validate/req-123"))
    mock_httpx_client.get.return_value = mock_response

    with pytest.raises(ExternalServiceUnavailableException) as exc_info:
        adapter.validate_requester("req-123")

    assert "Validation Service Unavailable (500)" in str(exc_info.value)
    # Tenacity stops after 3 attempts
    assert mock_httpx_client.get.call_count == 3


def test_validation_retries_and_circuit_breaks_on_timeout(mock_httpx_client):
    adapter = HttpRequesterValidationAdapter("http://fake-url")
    
    # Simulate a network timeout request error
    timeout_request = Request("GET", "http://fake-url/validate/req-123")
    mock_httpx_client.get.side_effect = httpx.TimeoutException("Timeout", request=timeout_request)

    with pytest.raises(ExternalServiceUnavailableException) as exc_info:
        adapter.validate_requester("req-123")

    assert "Network Fault" in str(exc_info.value)
    # Tenacity stops after 3 attempts
    assert mock_httpx_client.get.call_count == 3
