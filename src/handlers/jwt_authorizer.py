import os
import json
import logging

logger = logging.getLogger()
logger.setLevel(logging.INFO)

def lambda_handler(event, context):
    logger.info(f"Autorizador JWT invocado: {json.dumps(event)}")
    token = event.get('authorizationToken', '')
    
    # Simulação de validação JWT. 
    # Em produção, usariamos pyjwt e JWKS para descriptografar/verificar a assinatura do provedor (Cognito/Auth0).
    if token and token.startswith("Bearer ") and "invalid" not in token.lower():
        effect = 'Allow'
    else:
        effect = 'Deny'
        
    policy = {
        "principalId": "simulated-jwt-user",
        "policyDocument": {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Action": "execute-api:Invoke",
                    "Effect": effect,
                    "Resource": event.get('methodArn')
                }
            ]
        }
    }
    
    logger.info(f"Retornando Política de Acesso: {effect}")
    return policy
