import httpx
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from src.application.ports.requester_validation_service import RequesterValidationService
from src.domain.exceptions import BusinessValidationException
from src.infrastructure.observability import get_logger

logger = get_logger(__name__)

# Basic custom Exception to wrap HTTP/Connection errors to allow Circuit Breaking
class ExternalServiceUnavailableException(Exception):
    pass

class HttpRequesterValidationAdapter(RequesterValidationService):
    """Adapter for Requester Validation using HTTP calls."""
    
    def __init__(self, base_url: str):
        self.base_url = base_url
    
    # Retry configuration: 
    # Starts at 2 seconds, doubles up to 10 seconds, max 3 attempts.
    # We only retry for external/infrastructure faults, not business rules (like 400).
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((ExternalServiceUnavailableException, httpx.RequestError)),
        reraise=True
    )
    def validate_requester(self, requester_id: str) -> bool:
        logger.info(f"Validating requester {requester_id} synchronously via HTTP.")
        
        url = f"{self.base_url}/validate/{requester_id}"
        
        try:
            # We use a timeout to ensure we don't block the Lambda/API forever
            with httpx.Client(timeout=5.0) as client:
                response = client.get(url)
                
            if response.status_code == 200:
                logger.info(f"Requester {requester_id} is explicitly valid.")
                return True
            elif response.status_code == 400 or response.status_code == 422:
                # Requester fails business rules, we must stop retrying immediately (Business Exception)
                logger.warning(f"Requester {requester_id} is explicitly invalid.")
                raise BusinessValidationException(f"Requester {requester_id} is invalid.")
            else:
                # 500, 502, 503, 504. Simulate Circuit breaker counting triggers.
                logger.error(f"External validation service returned unhealthy state {response.status_code}.")
                raise ExternalServiceUnavailableException(f"Validation Service Unavailable ({response.status_code})")
                
        except httpx.RequestError as exc:
            # Timeouts, Network errors, DNS issues
            logger.error(f"Network error while requesting {exc.request.url!r}. Triggering retry loop.")
            raise ExternalServiceUnavailableException(f"Network Fault: {str(exc)}")
