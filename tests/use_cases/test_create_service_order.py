import pytest
from decimal import Decimal

from src.application.use_cases.create_service_order import CreateServiceOrderUseCase, CreateServiceOrderCommand
from src.domain.exceptions import BusinessValidationException
from src.domain.entities.service_order import ServiceOrder

@pytest.fixture
def mock_repository(mocker):
    repo = mocker.Mock()
    repo.find_by_idempotency_key.return_value = None
    repo.save.return_value = None
    return repo

@pytest.fixture
def mock_validation_service(mocker):
    service = mocker.Mock()
    service.validate_requester.return_value = True
    return service

@pytest.fixture
def use_case(mock_repository, mock_validation_service):
    return CreateServiceOrderUseCase(
        repository=mock_repository,
        validation_service=mock_validation_service
    )

def test_successful_creation(use_case, mock_repository, mock_validation_service):
    # Arrange
    command = CreateServiceOrderCommand(
        idempotency_key="idemp-12345",
        requester_id="req-999",
        amount=Decimal("150.00")
    )
    
    # Act
    order, is_new = use_case.execute(command)
    
    # Assert
    assert is_new is True
    assert order.idempotency_key == "idemp-12345"
    assert order.status == "CREATED"
    
    # Ensure validation was called
    mock_validation_service.validate_requester.assert_called_once_with("req-999")
    
    # Ensure repository saved the NEW order
    mock_repository.save.assert_called_once()
    saved_entity = mock_repository.save.call_args[0][0]
    assert saved_entity == order

def test_idempotency_guarantee_returns_existing_without_processing(
    use_case, mock_repository, mock_validation_service
):
    # Arrange: Mock the repository to return an existing order simulating a retry
    existing_order = ServiceOrder(
        idempotency_key="idemp-conflict",
        requester_id="req-111",
        amount=Decimal("100.00"),
        status="CREATED"
    )
    mock_repository.find_by_idempotency_key.return_value = existing_order
    
    command = CreateServiceOrderCommand(
        idempotency_key="idemp-conflict",
        requester_id="req-111", # Doesn't matter because it shouldn't reach validation
        amount=Decimal("100.00")
    )
    
    # Act
    order, is_new = use_case.execute(command)
    
    # Assert
    assert is_new is False
    assert order == existing_order
    
    # Idempotency checks: Mocks MUST NOT have been called. 
    # The external service wasn't pinged nor was an event re-published.
    mock_validation_service.validate_requester.assert_not_called()
    mock_repository.save.assert_not_called()

def test_requester_validation_failure(
    use_case, mock_repository, mock_validation_service
):
    # Arrange: Validation service rejects the requester
    mock_validation_service.validate_requester.return_value = False
    
    command = CreateServiceOrderCommand(
        idempotency_key="idemp-invalid",
        requester_id="req-bad",
        amount=Decimal("50.00")
    )
    
    # Act & Assert
    with pytest.raises(BusinessValidationException, match="Requester req-bad is invalid."):
        use_case.execute(command)
        
    # The flow broke, assert states weren't changed
    mock_repository.save.assert_not_called()
