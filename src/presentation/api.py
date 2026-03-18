import os
from contextlib import asynccontextmanager
from decimal import Decimal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from src.application.ports.service_order_repository import ServiceOrderRepository
from src.application.use_cases.create_service_order import (
    CreateServiceOrderCommand, 
    CreateServiceOrderUseCase
)
from src.domain.exceptions import BusinessValidationException, IdempotencyConflictException
from src.infrastructure.adapters.aws_event_publisher import AwsEventPublisherAdapter
from src.infrastructure.adapters.http_requester_validation import (
    ExternalServiceUnavailableException, 
    HttpRequesterValidationAdapter
)
from src.infrastructure.observability import get_logger

logger = get_logger(__name__)

# Try to load .env file for local development convenience
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from src.infrastructure.adapters.dynamodb_service_order_repository import DynamoDbServiceOrderRepository

aws_endpoint_url = os.getenv("AWS_ENDPOINT_URL")

# Global instances of our adapters
# Provide real table name or rely on environment variables
table_name = os.getenv("DYNAMODB_TABLE_NAME", "transaction_ledger_orders")
repository = DynamoDbServiceOrderRepository(table_name=table_name, endpoint_url=aws_endpoint_url)

# Configure External Adapters (relying on Environment Variables)
validation_service = HttpRequesterValidationAdapter(base_url=os.getenv("VALIDATION_URL", "https://api.validador-externo.com"))

# Wire the use-case
create_order_use_case = CreateServiceOrderUseCase(
    repository=repository,
    validation_service=validation_service
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    import httpx
    import boto3
    import time
    from botocore.exceptions import BotoCoreError, ClientError

    logger.info("Initializing Health Checks for external dependencies...")
    max_retries = 5
    retry_delay = 5

    # 1. Check Wiremock (Validation Service)
    val_url = os.getenv("VALIDATION_URL", "https://api.validador-externo.com")
    if "localhost" in val_url or "wiremock" in val_url:
        logger.info(f"Checking Wiremock at {val_url}...")
        for attempt in range(max_retries):
            try:
                # Wiremock admin ping
                async with httpx.AsyncClient(timeout=2.0) as client:
                    resp = await client.get(f"{val_url}/__admin/")
                    resp.raise_for_status()
                    logger.info("Wiremock is ONLINE.")
                    break
            except Exception as e:
                if attempt == max_retries - 1:
                    logger.error("Failed to connect to Wiremock. Boot aborted.")
                    raise RuntimeError("Wiremock dependency is offline.") from e
                logger.warning(f"Wiremock offline. Retrying in {retry_delay}s... (Attempt {attempt+1}/{max_retries})")
                time.sleep(retry_delay)

    # 2. Check LocalStack (DynamoDB)
    if aws_endpoint_url:
        logger.info(f"Checking DynamoDB LocalStack at {aws_endpoint_url}...")
        for attempt in range(max_retries):
            try:
                dynamodb = boto3.client('dynamodb', endpoint_url=aws_endpoint_url, region_name='us-east-1')
                dynamodb.describe_table(TableName=table_name)
                logger.info("DynamoDB Table is ONLINE and accessible.")
                break
            except (BotoCoreError, ClientError) as e:
                # If table doesn't exist, it might be Initializing.
                if attempt == max_retries - 1:
                    logger.error("Failed to connect to DynamoDB or table missing. Boot aborted.")
                    raise RuntimeError(f"DynamoDB dependency is offline: {e}") from e
                logger.warning(f"DynamoDB offline or table missing. Retrying in {retry_delay}s... (Attempt {attempt+1}/{max_retries})")
                time.sleep(retry_delay)

    logger.info("All essential dependencies are healthy. Application is ready to receive traffic.")
    yield
    logger.info("Shutting down Application...")

app = FastAPI(title="OS Transaction Ledger", lifespan=lifespan)

# --- Exception Handlers Mapping ---

@app.exception_handler(IdempotencyConflictException)
async def idempotency_exception_handler(request: Request, exc: IdempotencyConflictException):
    logger.info("Conflict gracefully handled via idempotency.", extra={"error": str(exc)})
    # Clean Architecture and Idempotency states we just return 200 OK
    return JSONResponse(status_code=200, content={"message": "Order already processed."})

@app.exception_handler(BusinessValidationException)
async def business_validation_exception_handler(request: Request, exc: BusinessValidationException):
    logger.warning("Business validation error occurred", extra={"error": str(exc)})
    return JSONResponse(status_code=422, content={"detail": str(exc)})

# Catch circuit-breaker / external failures
@app.exception_handler(ExternalServiceUnavailableException)
async def external_dependency_exception_handler(request: Request, exc: ExternalServiceUnavailableException):
    logger.error("Circuited broke or downstream unavailable.", extra={"error": str(exc)})
    return JSONResponse(status_code=503, content={"detail": "Service Temporarily Unavailable due to upstream issues."})


# --- Schemas ---

class CreateOrderRequestDTO(BaseModel):
    idempotency_key: str
    requester_id: str
    amount: Decimal

# --- Endpoints ---

@app.post("/service-orders/")
async def create_service_order(payload: CreateOrderRequestDTO):
    logger.info("Received request to create service order.")
    
    command = CreateServiceOrderCommand(
        idempotency_key=payload.idempotency_key,
        requester_id=payload.requester_id,
        amount=payload.amount
    )
    
    try:
        # Since Python's Use Case in this example is synchronous (boto3 blocks/httpx blocks), 
        # normally you would run this in a threadpool in async-FastAPI. 
        # Using directly for simplicity of the architectural requirement.
        order, is_new = create_order_use_case.execute(command)
        
        response_dict = order.to_dict()
        response_dict["_metadata"] = {"is_new_creation": is_new}
        
        status = 201 if is_new else 200
        return JSONResponse(status_code=status, content=response_dict)
        
    except Exception as e:
        logger.error(f"Unhandled Exception: {e}", exc_info=True)
        raise
