class DomainException(Exception):
    """Base exception for all domain-related errors."""
    pass


class BusinessValidationException(DomainException):
    """Raised when a business rule/validation fails."""
    pass


class IdempotencyConflictException(DomainException):
    """Raised when an idempotency conflict occurs."""
    pass
