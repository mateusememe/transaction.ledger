from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from src.domain.entities.service_order import ServiceOrder
from src.domain.exceptions import BusinessValidationException, IdempotencyConflictException
from src.presentation.api import app

client = TestClient(app)


@pytest.fixture
def mock_create_order_use_case(mocker):
    # Mocking the use case instance located in presentation module
    return mocker.patch("src.presentation.api.create_order_use_case")


def test_api_post_success_new_order(mock_create_order_use_case):
    # Act: Use case successfully processes standard order creation
    mock_order = ServiceOrder(
        idempotency_key="idemp-fastapi",
        requester_id="req-fastapi",
        amount=Decimal("1500.50"),
        status="CREATED"
    )
    mock_create_order_use_case.execute.return_value = (mock_order, True)
    
    response = client.post(
        "/service-orders/",
        json={"idempotency_key": "idemp-fastapi", "requester_id": "req-fastapi", "amount": 1500.50}
    )

    assert response.status_code == 201
    assert response.json()["_metadata"]["is_new_creation"] is True
    assert response.json()["status"] == "CREATED"


def test_api_post_idempotency_conflict_returns_200(mock_create_order_use_case):
    # Act: Simulating the idempotency condition (UseCase raises none, returns False)
    mock_order = ServiceOrder(
        idempotency_key="idemp-fastapi",
        requester_id="req-fastapi",
        amount=Decimal("1500.50"),
        status="CREATED"
    )
    mock_create_order_use_case.execute.return_value = (mock_order, False)
    
    response = client.post(
        "/service-orders/",
        json={"idempotency_key": "idemp-fastapi", "requester_id": "req-fastapi", "amount": 1500.50}
    )

    # Clean Architecture logic: 200 OK because operation processed safely
    assert response.status_code == 200
    assert response.json()["_metadata"]["is_new_creation"] is False


def test_api_post_business_validation_error_returns_422(mock_create_order_use_case):
    # Act: Mocking BusinessValidationException
    mock_create_order_use_case.execute.side_effect = BusinessValidationException("Requester req-invalid is invalid.")

    response = client.post(
        "/service-orders/",
        json={"idempotency_key": "test", "requester_id": "req-invalid", "amount": 5.0}
    )

    # Handled via global exception handler
    assert response.status_code == 422
    assert response.json() == {"detail": "Requester req-invalid is invalid."}
