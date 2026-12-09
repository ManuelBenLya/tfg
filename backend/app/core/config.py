from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> parents[2] = backend/, parents[3] = raíz del repositorio
_BACKEND_DIR = Path(__file__).resolve().parents[2]
_ROOT_DIR = _BACKEND_DIR.parent


class Settings(BaseSettings):
    PROJECT_NAME: str = "API Monitorización TFG"

    DATABASE_URL: str = "postgresql://db_user:db_password@localhost:5432/app_db"

    # Secretos obligatorios: sin valor por defecto para que la aplicación NO arranque
    # con claves conocidas. Genera valores con:
    #   python -c "import secrets; print(secrets.token_hex(32))"
    SECRET_KEY: str = Field(min_length=32)
    MASTER_SECRET_KEY: str = Field(min_length=16)

    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "alertas@sitem.com"

    # Se lee el .env de la raíz (el mismo que usa docker compose) y, si existe, el de backend/,
    # que tiene prioridad. Las variables de entorno reales tienen prioridad sobre ambos.
    model_config = SettingsConfigDict(
        env_file=(_ROOT_DIR / ".env", _BACKEND_DIR / ".env"),
        extra="ignore",
    )


# Instancia singleton importable desde cualquier módulo del proyecto
settings = Settings()
