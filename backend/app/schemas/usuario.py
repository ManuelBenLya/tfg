from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from uuid import UUID

from app.core.webhooks import (
    PREFIJOS_DISCORD,
    PREFIJOS_SLACK,
    es_webhook_discord_valido,
    es_webhook_slack_valido,
)
from app.models.enums import RolUsuario


class RegistroEmpresaCreate(BaseModel):
    """Datos para el alta de una nueva empresa y su administrador raíz."""
    nombre_empresa: str = Field(min_length=1)
    email: EmailStr
    password: str = Field(min_length=8)


class UsuarioBase(BaseModel):
    email: str
    rol: str = RolUsuario.USUARIO.value


class UsuarioCreate(BaseModel):
    """Datos para la creación de un empleado por parte de un administrador."""
    email: EmailStr
    password: str = Field(min_length=8)
    # Solo se admiten los roles definidos en el enum (antes era texto libre)
    rol: RolUsuario = RolUsuario.USUARIO


class UsuarioResumen(BaseModel):
    """Vista mínima de un usuario para listados: sin webhooks ni preferencias personales."""
    id: UUID
    email: str
    rol: str

    model_config = ConfigDict(from_attributes=True)


class UsuarioResponse(UsuarioBase):
    """Perfil completo del propio usuario (/me); excluye la contraseña."""
    id: UUID
    empresa_id: UUID
    discord_webhook: str | None = None
    slack_webhook: str | None = None
    recibir_alertas_email: bool | None = True

    model_config = ConfigDict(from_attributes=True)


class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    email: str | None = None


class AjustesUpdate(BaseModel):
    discord_webhook: str | None = None
    slack_webhook: str | None = None
    recibir_alertas_email: bool | None = True

    @field_validator("discord_webhook")
    @classmethod
    def validar_discord(cls, valor: str | None) -> str | None:
        if valor is None or not valor.strip():
            return None  # cadena vacía = eliminar el webhook
        if not es_webhook_discord_valido(valor):
            raise ValueError(f"El webhook de Discord debe empezar por {PREFIJOS_DISCORD[0]}")
        return valor.strip()

    @field_validator("slack_webhook")
    @classmethod
    def validar_slack(cls, valor: str | None) -> str | None:
        if valor is None or not valor.strip():
            return None
        if not es_webhook_slack_valido(valor):
            raise ValueError(f"El webhook de Slack debe empezar por {PREFIJOS_SLACK[0]}")
        return valor.strip()


class EmpresaSMTPResponse(BaseModel):
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_user: str | None = None
    smtp_from: str | None = None
    has_password: bool = False

    model_config = ConfigDict(from_attributes=True)


class EmpresaSMTPUpdate(BaseModel):
    smtp_host: str | None = None
    smtp_port: int | None = Field(default=None, ge=1, le=65535)
    smtp_user: str | None = None
    # Vacío = mantener la contraseña guardada
    smtp_password: str | None = None
    smtp_from: str | None = None

    @field_validator("smtp_host", "smtp_user", "smtp_from")
    @classmethod
    def vacio_a_none(cls, valor: str | None) -> str | None:
        if valor is None or not valor.strip():
            return None
        return valor.strip()


# -------------------------------------------------------------------
# CONTRASEÑAS
# -------------------------------------------------------------------
class CambioPassword(BaseModel):
    """El propio usuario cambia su contraseña (necesita la actual)."""
    password_actual: str
    password_nueva: str = Field(min_length=8)


class PasswordNueva(BaseModel):
    """Un administrador asigna una contraseña temporal a un miembro de su equipo."""
    password_nueva: str = Field(min_length=8)


class SolicitudRecuperacion(BaseModel):
    email: EmailStr


class RestablecerPassword(BaseModel):
    token: str
    password_nueva: str = Field(min_length=8)
