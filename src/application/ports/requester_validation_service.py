from abc import ABC, abstractmethod


class RequesterValidationService(ABC):
    """Port for external Requester Validation Service."""
    
    @abstractmethod
    def validate_requester(self, requester_id: str) -> bool:
        """Validates if a requester is valid.
        
        Raises BusinessValidationException if explicitly invalid,
        or returns True if valid.
        """
        pass
