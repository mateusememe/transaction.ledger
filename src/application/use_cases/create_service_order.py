from dataclasses import dataclass
from decimal import Decimal
from typing import Tuple

from src.application.ports.requester_validation_service import RequesterValidationService
from src.application.ports.service_order_repository import ServiceOrderRepository
from src.domain.entities.service_order import ServiceOrder
from src.domain.exceptions import BusinessValidationException


@dataclass
class CreateServiceOrderCommand:
    idempotency_key: str
    requester_id: str
    amount: Decimal


class CreateServiceOrderUseCase:
    """Use case for creating a new Service Order."""
    
    def __init__(
        self, 
        repository: ServiceOrderRepository,
        validation_service: RequesterValidationService
    ):
        self.repository = repository
        self.validation_service = validation_service
        
    def execute(self, command: CreateServiceOrderCommand) -> Tuple[ServiceOrder, bool]:
        """Executes the creation of a service order.
        
        Returns:
            Tuple[ServiceOrder, bool]: The order and a boolean indicating if it was newly created (True) 
                                       or returned from existing idempotency key (False).
        """
        # 1. Check for existing idempotency key
        existing_order = self.repository.find_by_idempotency_key(command.idempotency_key)
        if existing_order:
            # Already exists, return successful without throwing 500 or reprocessing
            return existing_order, False
            
        # 2. Validate the requester (throws BusinessValidationException if invalid)
        is_valid = self.validation_service.validate_requester(command.requester_id)
        if not is_valid:
            raise BusinessValidationException(f"Requester {command.requester_id} is invalid.")
            
        # 3. Instantiate the Entity
        new_order = ServiceOrder(
            idempotency_key=command.idempotency_key,
            requester_id=command.requester_id,
            amount=command.amount,
            status="CREATED"
        )
        
        # 4. Save to the database (Transactional Outbox: DynamoDB Streams will handle the rest)
        self.repository.save(new_order)
        
        # 5. Return the saved entity
        return new_order, True
