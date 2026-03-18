import os
import json
import logging
import boto3

logger = logging.getLogger()
logger.setLevel(logging.INFO)

sqs_queue_url = os.getenv("SQS_QUEUE_URL")
aws_endpoint_url = os.getenv("AWS_ENDPOINT_URL")

# Boto3 client pointing to LocalStack (or real AWS if endpoint_url is None)
sqs_client = boto3.client("sqs", endpoint_url=aws_endpoint_url)

def lambda_handler(event, context):
    """
    Standalone AWS Lambda Handler for DynamoDB Streams.
    Implements the Transactional Outbox Pattern by reading CDC events
    and publishing them directly into the SQS Message Bus.
    """
    records = event.get('Records', [])
    logger.info(f"CDC Processor: Received {len(records)} records from DynamoDB Stream")
    
    for record in records:
        if record.get('eventName') == 'INSERT':
            new_image = record.get('dynamodb', {}).get('NewImage', {})
            
            try:
                # Unmarshal DynamoDB JSON format to native Python 
                idempotency_key = new_image.get('idempotency_key', {}).get('S')
                requester_id = new_image.get('requester_id', {}).get('S')
                amount = new_image.get('amount', {}).get('N')
                status = new_image.get('status', {}).get('S')
                created_at = new_image.get('created_at', {}).get('S')
                
                payload = {
                    "event_type": "ServiceOrderCreated",
                    "data": {
                        "idempotency_key": idempotency_key,
                        "requester_id": requester_id,
                        "amount": float(amount) if amount else 0.0,
                        "status": status,
                        "created_at": created_at
                    }
                }
                
                logger.info(f"CDC Processor: Publishing event for order {idempotency_key} to SQS.")
                
                sqs_client.send_message(
                    QueueUrl=sqs_queue_url,
                    MessageBody=json.dumps(payload),
                    MessageAttributes={
                        'EventType': {
                            'DataType': 'String',
                            'StringValue': 'ServiceOrderCreated'
                        }
                    }
                )
            except Exception as e:
                logger.error(f"CDC Processor: Failed to process stream record {e}")
                # Real world: DLQ handling or Raise to retry block
                raise

    return {"statusCode": 200, "body": "Successfully processed DynamoDB stream records."}
