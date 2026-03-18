from abc import ABC, abstractmethod

from src.domain.entities.service_order import ServiceOrder


class EventPublisher(ABC):
    """Port for publishing domain events to a message bus."""
    
    @abstractmethod
    def publish_order_created(self, order: ServiceOrder) -> None:
        """Publishes an event indicating a Service Order was created."""
        pass
