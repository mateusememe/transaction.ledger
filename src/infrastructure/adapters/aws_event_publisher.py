import json

import boto3
from botocore.exceptions import ClientError

from src.application.ports.event_publisher import EventPublisher
from src.domain.entities.service_order import ServiceOrder
from src.infrastructure.observability import get_logger

logger = get_logger(__name__)

from typing import Optional

class AwsEventPublisherAdapter(EventPublisher):
    """Event Publisher adapter implementation using AWS SQS via boto3."""
    
    def __init__(self, queue_url: str, region_name: str = "us-east-1", endpoint_url: Optional[str] = None):
        self.queue_url = queue_url
        # Initializing boto3 SQS client
        self.sqs_client = boto3.client("sqs", region_name=region_name, endpoint_url=endpoint_url)

    def publish_order_created(self, order: ServiceOrder) -> None:
        """Publishes the created Service Order to the SQS queue as a JSON payload."""
        payload_dict = order.to_dict()
        message_body = json.dumps(payload_dict)
        
        try:
            logger.info(
                f"Publishing `order_created` event to SQS for idempotent key: {order.idempotency_key}"
            )
            response = self.sqs_client.send_message(
                QueueUrl=self.queue_url,
                MessageBody=message_body,
                MessageAttributes={
                    'EventType': {
                        'DataType': 'String',
                        'StringValue': 'ServiceOrderCreated'
                    }
                }
            )
            logger.info(f"Successfully published event. MessageId: {response.get('MessageId')}")
            
        except ClientError as e:
            logger.error(f"Failed to publish event to SQS: {e}", exc_info=True)
            # In a resilient messaging architecture outbox pattern might be considered
            # Currently raising so the Lambda/Controller knows it failed 
            # (although idempotency allows us to retry safely next time)
            raise RuntimeError(f"AWS SQS Event Publishing failed: {str(e)}")
