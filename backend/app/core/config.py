from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> parents[2] = backend/, parents[3] = raíz del repositorio
_BACKEND_DIR = Path(__file__).resolve().parents[2]
_ROOT_DIR = _BACKEND_DIR.parent


class Settings(BaseSettings):
    PROJECT_NAME: str = "SMI - Sistema de Monitorización de Infraestructura"

    DATABASE_URL: str = "postgresql://db_user:db_password@localhost:5432/app_db"

    # Secretos obligatorios: sin valor por defecto para que la aplicación NO arranque
    # con claves conocidas. Genera valores con:
    #   python -c "import secrets; print(secrets.token_hex(32))"
    SECRET_KEY: str = Field(min_length=32)
    MASTER_SECRET_KEY: str = Field(min_length=16)

    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    # Validez del enlace de "he olvidado mi contraseña"
    RESET_TOKEN_EXPIRE_MINUTES: int = 30

    # URL pública del panel web: se usa para construir el enlace de restablecimiento de contraseña
    FRONTEND_URL: str = "http://localhost:3000"

    # Orígenes permitidos por CORS, separados por comas (p. ej. "https://mi-panel.vercel.app").
    # "*" permite cualquiera: es aceptable porque la API se autentica con un token en la
    # cabecera Authorization (no con cookies), pero en producción conviene restringirlo.
    CORS_ORIGINS: str = "*"

    # Límite de intentos de login fallidos (por email y por IP) dentro de la ventana indicada
    LOGIN_MAX_INTENTOS: int = 5
    LOGIN_MAX_INTENTOS_IP: int = 20
    LOGIN_VENTANA_MINUTOS: int = 15

    # Retención de datos: las métricas y las alertas resueltas más antiguas se borran
    # periódicamente para que la base de datos no crezca sin límite. 0 = no borrar nunca.
    RETENCION_METRICAS_DIAS: int = 30
    RETENCION_ALERTAS_DIAS: int = 90
    # El registro de auditoría se guarda más tiempo: sirve para revisar cambios y accesos pasados
    RETENCION_AUDITORIA_DIAS: int = 365
    # Tareas periódicas en segundo plano: la retención, la alerta de agentes desconectados y el
    # recálculo horario de las líneas base de los umbrales dinámicos
    MANTENIMIENTO_AUTOMATICO: bool = True
    MANTENIMIENTO_INTERVALO_HORAS: int = 6

    # Segundos sin recibir métricas a partir de los cuales un servidor se considera Offline
    SEGUNDOS_PARA_OFFLINE: int = 30

    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    # Si se deja vacío se usa SMTP_USER como remitente
    SMTP_FROM: str = ""

    # Se lee el .env de la raíz (el mismo que usa docker compose) y, si existe, el de backend/,
    # que tiene prioridad. Las variables de entorno reales tienen prioridad sobre ambos.
    model_config = SettingsConfigDict(
        env_file=(_ROOT_DIR / ".env", _BACKEND_DIR / ".env"),
        extra="ignore",
    )

    @property
    def cors_origins_lista(self) -> list[str]:
        return [origen.strip() for origen in self.CORS_ORIGINS.split(",") if origen.strip()]


# Instancia singleton importable desde cualquier módulo del proyecto
settings = Settings()
