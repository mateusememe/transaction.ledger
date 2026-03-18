from abc import ABC, abstractmethod
from typing import Any, Dict


class Serializable(ABC):
    """Abstract base class for entities that can be serialized to a dictionary."""
    
    @abstractmethod
    def to_dict(self) -> Dict[str, Any]:
        """Convert the entity to a dictionary representation."""
        pass
