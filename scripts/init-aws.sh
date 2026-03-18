#!/bin/bash
echo "Initializing local AWS resources using awslocal (LocalStack CLI)..."

# Common Tags for all resources
TAG_ARGS="CostCenter=Finance,Project=TransactionLedger"
KEY_TAGS="Key=CostCenter,Value=Finance Key=Project,Value=TransactionLedger"

echo "Creating CloudWatch Log Group for CDC Lambda..."
awslocal logs create-log-group --log-group-name /aws/lambda/cdc-outbox-processor --tags $TAG_ARGS

echo "Creating SQS DLQ: transaction-events-dlq..."
awslocal sqs create-queue --queue-name transaction-events-dlq --region us-east-1 --tags $TAG_ARGS

DLQ_ARN=$(awslocal sqs get-queue-attributes --queue-url http://sqs.us-east-1.localhost.localstack.cloud:4566/000000000000/transaction-events-dlq --attribute-names QueueArn --query 'Attributes.QueueArn' --output text)
echo "DLQ ARN: $DLQ_ARN"

echo "Creating Main SQS Queue: transaction-events (attached to DLQ)..."
awslocal sqs create-queue \
    --queue-name transaction-events \
    --region us-east-1 \
    --tags $TAG_ARGS \
    --attributes "{\"RedrivePolicy\": \"{\\\"deadLetterTargetArn\\\":\\\"$DLQ_ARN\\\",\\\"maxReceiveCount\\\":\\\"3\\\"}\"}"

echo "Creating DynamoDB Table: transaction_ledger_orders (with Streams enabled)..."
awslocal dynamodb create-table \
    --table-name transaction_ledger_orders \
    --attribute-definitions AttributeName=idempotency_key,AttributeType=S \
    --key-schema AttributeName=idempotency_key,KeyType=HASH \
    --billing-mode PAY_PER_REQUEST \
    --stream-specification StreamEnabled=true,StreamViewType=NEW_IMAGE \
    --tags $KEY_TAGS \
    --region us-east-1

STREAM_ARN=$(awslocal dynamodb describe-table --table-name transaction_ledger_orders | grep LatestStreamArn | awk -F'"' '{print $4}')
echo "DynamoDB Stream ARN: $STREAM_ARN"

echo "Instanciando SNS Topic e CloudWatch Alarm para DLQ..."
SNS_TOPIC_ARN=$(awslocal sns create-topic --name dlq-alerts --tags $KEY_TAGS --query 'TopicArn' --output text)

awslocal cloudwatch put-metric-alarm \
    --alarm-name DLQ-Messages-Alarm \
    --alarm-description "Alerta de Poison Pills retidos na DLQ" \
    --metric-name ApproximateNumberOfMessagesVisible \
    --namespace AWS/SQS \
    --statistic Sum \
    --period 60 \
    --threshold 1 \
    --comparison-operator GreaterThanOrEqualToThreshold \
    --dimensions Name=QueueName,Value=transaction-events-dlq \
    --evaluation-periods 1 \
    --alarm-actions $SNS_TOPIC_ARN \
    --tags $KEY_TAGS

echo "Installing zip utility for Lambda deployment..."
apt-get update && apt-get install -y zip

echo "Packaging Lambdas..."
cd /opt/handlers && zip lambda.zip dynamodb_stream_handler.py && zip auth.zip jwt_authorizer.py

echo "Deploying Lambda function cdc-outbox-processor..."
awslocal lambda create-function \
    --function-name cdc-outbox-processor \
    --runtime python3.11 \
    --handler dynamodb_stream_handler.lambda_handler \
    --role arn:aws:iam::000000000000:role/lambda-role \
    --zip-file fileb://lambda.zip \
    --tags $TAG_ARGS \
    --environment Variables="{SQS_QUEUE_URL=http://sqs.us-east-1.localhost.localstack.cloud:4566/000000000000/transaction-events,AWS_ENDPOINT_URL=http://localhost:4566}"

echo "Deploying Lambda JWT Authorizer..."
awslocal lambda create-function \
    --function-name api-gateway-authorizer \
    --runtime python3.11 \
    --handler jwt_authorizer.lambda_handler \
    --role arn:aws:iam::000000000000:role/lambda-role \
    --tags $TAG_ARGS \
    --zip-file fileb://auth.zip

echo "Creating Event Source Mapping with DLQ and Poison Pill Protection..."
awslocal lambda create-event-source-mapping \
    --function-name cdc-outbox-processor \
    --batch-size 1 \
    --starting-position LATEST \
    --event-source-arn $STREAM_ARN \
    --maximum-retry-attempts 3 \
    --destination-config "OnFailure={Destination=$DLQ_ARN}"

echo "========================================================"
echo "Creating AWS API Gateway (Auth, Throttling & Caching)"
echo "========================================================"
API_ID=$(awslocal apigateway create-rest-api --name 'transaction-gateway' --tags $TAG_ARGS --region us-east-1 --query 'id' --output text)
PARENT_ID=$(awslocal apigateway get-resources --rest-api-id $API_ID --region us-east-1 --query 'items[0].id' --output text)

AUTH_ARN=$(awslocal lambda get-function --function-name api-gateway-authorizer --query 'Configuration.FunctionArn' --output text)

echo "Creating API Gateway Custom Lambda Authorizer..."
AUTHORIZER_ID=$(awslocal apigateway create-authorizer \
    --rest-api-id $API_ID \
    --name 'JWT_Token_Authorizer' \
    --type TOKEN \
    --authorizer-uri "arn:aws:apigateway:us-east-1:lambda:path/2015-03-31/functions/$AUTH_ARN/invocations" \
    --identity-source 'method.request.header.Authorization' \
    --region us-east-1 \
    --query 'id' --output text)

RESOURCE_ID=$(awslocal apigateway create-resource --rest-api-id $API_ID --parent-id $PARENT_ID --path-part service-orders --region us-east-1 --query 'id' --output text)

echo "Creating POST Method secured by Lambda Authorizer..."
awslocal apigateway put-method \
    --rest-api-id $API_ID \
    --resource-id $RESOURCE_ID \
    --http-method POST \
    --authorization-type "CUSTOM" \
    --authorizer-id $AUTHORIZER_ID \
    --region us-east-1

awslocal apigateway put-integration \
    --rest-api-id $API_ID \
    --resource-id $RESOURCE_ID \
    --http-method POST \
    --type HTTP_PROXY \
    --integration-http-method POST \
    --uri http://host.docker.internal:8000/service-orders/ \
    --region us-east-1

echo "Deploying API Gateway & Enabing Edge Caching..."
awslocal apigateway create-deployment --rest-api-id $API_ID --stage-name prod --region us-east-1

awslocal apigateway update-stage \
    --rest-api-id $API_ID \
    --stage-name prod \
    --patch-operations op=replace,path=/cacheClusterEnabled,value=true op=replace,path=/cacheClusterSize,value=0.5

PLAN_ID=$(awslocal apigateway create-usage-plan \
    --name "Basic-Plan" \
    --throttle burstLimit=20,rateLimit=10 \
    --api-stages apiId=$API_ID,stage=prod \
    --tags $KEY_TAGS \
    --region us-east-1 \
    --query 'id' --output text)

echo "AWS API Gateway deployed! Access it at: http://localhost:4566/restapis/$API_ID/prod/_user_request_/service-orders"
echo "OBS: Requires Header 'Authorization: Bearer <token>' for access."
echo "LocalStack AWS resources completely initialized."
