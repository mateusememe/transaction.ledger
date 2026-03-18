from abc import ABC, abstractmethod
from typing import Optional

from src.domain.entities.service_order import ServiceOrder


class ServiceOrderRepository(ABC):
    """Port for Service Order persistence."""
    
    @abstractmethod
    def save(self, order: ServiceOrder) -> None:
        """Saves a Service Order to the repository."""
        pass
        
    @abstractmethod
    def find_by_idempotency_key(self, idempotency_key: str) -> Optional[ServiceOrder]:
        """Finds a Service Order by its idempotency key."""
        pass
