#!/bin/sh
# Aplica las migraciones pendientes antes de arrancar la API.
# Sin este paso, un `docker compose up` sobre una base de datos vacía dejaba la API sin tablas.
set -e

echo "Aplicando migraciones de base de datos (alembic upgrade head)..."
alembic upgrade head

# Render (y otras plataformas) indican el puerto en $PORT; en local se usa 8000.
# --proxy-headers + --forwarded-allow-ips: detrás del proxy de Render la IP del cliente llega
# en X-Forwarded-For; sin esto la API veía siempre la IP del proxy (IP de los agentes y
# límite de intentos de login por IP). El contenedor solo es accesible a través del proxy.
echo "Arrancando la API en el puerto ${PORT:-8000}..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" \
    --proxy-headers --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-*}"
