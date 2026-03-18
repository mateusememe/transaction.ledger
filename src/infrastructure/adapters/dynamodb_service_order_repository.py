import os
from decimal import Decimal
from typing import Optional

import boto3
from botocore.exceptions import ClientError

from src.application.ports.service_order_repository import ServiceOrderRepository
from src.domain.entities.service_order import ServiceOrder
from src.domain.exceptions import IdempotencyConflictException
from src.infrastructure.observability import get_logger

logger = get_logger(__name__)

class DynamoDbServiceOrderRepository(ServiceOrderRepository):
    """DynamoDB implementation of the ServiceOrderRepository."""

    def __init__(self, table_name: str, region_name: str = "us-east-1", endpoint_url: Optional[str] = None):
        self.table_name = table_name
        # Typically initialized outside or passed via dependency injection, 
        # instantiated here for simplicity.
        self.client = boto3.client("dynamodb", region_name=region_name, endpoint_url=endpoint_url)

    def save(self, order: ServiceOrder) -> None:
        """
        Saves the ServiceOrder to DynamoDB.
        Uses Conditional Writes to enforce idempotency natively at the database level
        in case of race conditions that pass the `find` check.
        """
        try:
            logger.info(f"Attempting to save order with idempotency_key {order.idempotency_key} to DynamoDB.")
            
            # Simple conversion for Boto3 DynamoDB JSON format
            item = {
                "idempotency_key": {"S": order.idempotency_key},
                "requester_id": {"S": order.requester_id},
                "amount": {"N": str(order.amount)},
                "status": {"S": order.status},
                "created_at": {"S": order.created_at.isoformat()}
            }

            self.client.put_item(
                TableName=self.table_name,
                Item=item,
                ConditionExpression="attribute_not_exists(idempotency_key)"
            )
            logger.info(f"Order {order.idempotency_key} saved successfully.")
            
        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code")
            if error_code == "ConditionalCheckFailedException":
                logger.warning(f"Idempotency conflict detected for key {order.idempotency_key} at DB level.")
                raise IdempotencyConflictException(f"Order {order.idempotency_key} already exists.")
            logger.error(f"Failed to save order to DynamoDB: {e}", exc_info=True)
            raise RuntimeError(f"DynamoDB operation failed: {e}")

    def find_by_idempotency_key(self, idempotency_key: str) -> Optional[ServiceOrder]:
        """Finds a Service Order by its idempotency key."""
        try:
            logger.info(f"Querying order with idempotency_key {idempotency_key}.")
            response = self.client.get_item(
                TableName=self.table_name,
                Key={"idempotency_key": {"S": idempotency_key}}
            )
            
            item = response.get("Item")
            if not item:
                return None
                
            return ServiceOrder(
                idempotency_key=item["idempotency_key"]["S"],
                requester_id=item["requester_id"]["S"],
                amount=Decimal(item["amount"]["N"]),
                status=item["status"]["S"]
                # created_at is handled by pydantic automatically or can be parsed
            )
            
        except ClientError as e:
            logger.error(f"Failed to fetch order from DynamoDB: {e}", exc_info=True)
            raise RuntimeError(f"DynamoDB operation failed: {e}")
