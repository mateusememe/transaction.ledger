import datetime
from decimal import Decimal
from typing import Any, Dict

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.domain.exceptions import BusinessValidationException
from src.domain.seedwork.serializable import Serializable


class ServiceOrder(BaseModel, Serializable):
    """Service Order domain entity."""
    
    model_config = ConfigDict(arbitrary_types_allowed=True)
    
    idempotency_key: str = Field(..., description="Unique key indicating the idempotency of the order")
    requester_id: str = Field(..., description="ID of the requester")
    amount: Decimal = Field(..., description="Transaction amount, must be greater than 0")
    status: str = Field(default="PENDING", description="Status of the service order")
    created_at: datetime.datetime = Field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc)
    )
    
    @field_validator("amount")
    @classmethod
    def validate_amount(cls, v: Decimal) -> Decimal:
        if v <= 0:
            raise BusinessValidationException("Amount must be greater than zero.")
        return v
    
    def to_dict(self) -> Dict[str, Any]:
        """Serialize the entity. Ensures dates are ISO 8601 strings."""
        data = self.model_dump()
        
        # Explicit datetime to ISO 8601 formatting
        if isinstance(self.created_at, datetime.datetime):
            data["created_at"] = self.created_at.isoformat()
            
        # Convert decimal to string for safe JSON serialization
        if isinstance(self.amount, Decimal):
            data["amount"] = str(self.amount)
            
        return data
