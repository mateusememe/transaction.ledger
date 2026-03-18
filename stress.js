import http from 'k6/http';
import { check, sleep } from 'k6';

export const options = {
  stages: [
    { duration: '30s', target: 10000 },  // Ramp-up: sobe para 100 usuários virtuais
    { duration: '1m', target: 1000 },   // Sustenta a carga (simula um pico)
    { duration: '30s', target: 0 },    // Ramp-down
  ],
};

// Bate direto no API Gateway LocalStack (Throttling + JWT Auth habilitados)
const API_GATEWAY_ID = 'tqu8dfxv01';

export default function () {
  const url = `http://localhost:4566/restapis/${API_GATEWAY_ID}/prod/_user_request_/service-orders`;

  const params = {
    headers: {
      'Content-Type': 'application/json',
      'Authorization': 'Bearer test-token-123'
    },
  };

  // Sorteia um dos 4 cenários (roleta de caos):
  const dice = Math.random();
  let payload;
  let scenarioName = "";

  if (dice < 0.25) {
    // Cenário 1: Happy Path / Criação Normal
    scenarioName = "Happy Path";
    payload = JSON.stringify({
      idempotency_key: `key-happy-${__VU}-${__ITER}`,
      requester_id: 'req-123',
      amount: 150.00
    });
  } else if (dice < 0.50) {
    // Cenário 2: Re-tentativa Genuína (Idempotência Pura)
    // O mesmo usuário virtual enviará a mesma key na mesma iteração caso caia aqui
    scenarioName = "Genuin Retry";
    payload = JSON.stringify({
      idempotency_key: `key-retry-fixed-100`,
      requester_id: 'req-123',
      amount: 100.00
    });
  } else if (dice < 0.75) {
    // Cenário 3: Colisão de Hash (A mesma key, um amount diferente para simular fraude/erro crasso do cliente)
    // Nosso sistema DEVERIA dar conflito ou no mínimo o banco rejeitar (O código atual da 200 OK engolindo o erro conforme discutido)
    scenarioName = "Hash Collision / Fraud";
    payload = JSON.stringify({
      idempotency_key: `key-retry-fixed-100`, // Mesma chave do retry!
      requester_id: 'req-123',
      amount: 99999.00 // Mutou payload
    });
  } else {
    // Cenário 4: Poison Pill (Payload quebrado propositalmente na tipagem para quebrar a lambda ou forçar 422 Business Error)
    scenarioName = "Poison Pill Schema";
    payload = JSON.stringify({
      idempotency_key: `key-poison-${__ITER}`,
      requester_id: 'req-123',
      amount: "HACKED_STRING_NOT_DECIMAL" // API deve chutar com 422
    });
  }

  const res = http.post(url, payload, params);

  check(res, {
    'request completed without 500/503': (r) => r.status !== 500 && r.status !== 503,
    'FastAPI rejected poison pills (422)': (r) => scenarioName !== "Poison Pill Schema" || r.status === 422,
    'Idempotency respected (200/201)': (r) => scenarioName === "Poison Pill Schema" || r.status === 200 || r.status === 201,
  });

  sleep(1);
}
