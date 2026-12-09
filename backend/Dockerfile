# backend/Dockerfile
FROM python:3.12-slim

# Evita que Python escriba archivos .pyc y fuerza el output en consola
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Instalamos dependencias del sistema necesarias para compilar librerías como psycopg2
RUN apt-get update \
    && apt-get install -y gcc libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Copiamos e instalamos los requerimientos
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copiamos el resto del código
COPY . .

# Exponemos el puerto
EXPOSE 8000

# Aplica las migraciones y arranca Uvicorn (se invoca con sh para no depender del bit de ejecución)
CMD ["sh", "./docker-entrypoint.sh"]