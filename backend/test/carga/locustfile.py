"""
Prueba de carga: simula agentes enviando telemetría.

Los tokens de servidor NO se guardan en el repositorio. Pásalos por variable de entorno
(separados por comas) y el host con --host:

    SMI_AGENT_TOKENS="token1,token2" locust -f test/carga/locustfile.py --host=http://localhost:8000
"""
import os
import random

from locust import HttpUser, task, between

TOKENS_SERVIDORES = [t.strip() for t in os.environ.get("SMI_AGENT_TOKENS", "").split(",") if t.strip()]
if not TOKENS_SERVIDORES:
    raise SystemExit("Define SMI_AGENT_TOKENS con uno o más tokens de servidor separados por comas.")


class AgenteSimulado(HttpUser):
    wait_time = between(9, 11)

    def on_start(self):
        self.token = random.choice(TOKENS_SERVIDORES)

    @task
    def enviar_telemetria(self):
        payload = {
            "cpu_usage_pct": round(random.uniform(5.0, 95.0), 2),
            "disk_usage_pct": round(random.uniform(10.0, 90.0), 2),
            "disk_os_gb": round(random.uniform(30.0, 60.0), 2),
            "disk_db_gb": round(random.uniform(10.0, 200.0), 2),
            "disk_logs_gb": round(random.uniform(1.0, 20.0), 2),
            "disk_free_gb": round(random.uniform(50.0, 500.0), 2),
            "ram_usage_mb": int(random.uniform(1024, 16384)),
            "network_latency_ms": int(random.uniform(15, 120)),
            "discos_json": [{"montaje": "/", "estado": "ok"}]
        }

        headers = {
            "x-server-token": self.token,
            "Content-Type": "application/json"
        }

        with self.client.post("/api/metricas/", json=payload, headers=headers, catch_response=True) as response:
            if response.status_code in [200, 201]:
                response.success()
            else:
                response.failure(f"HTTP {response.status_code}: {response.text[:200]}")
