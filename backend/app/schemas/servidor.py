from pydantic import BaseModel, ConfigDict, Field
from typing import List
from uuid import UUID
from app.schemas.usuario import UsuarioResumen


class ServidorBase(BaseModel):
    nombre: str = Field(min_length=1, max_length=100)
    ip_direccion: str = Field(min_length=1, max_length=100)
    estado: str = "Offline"

class ServidorCreate(ServidorBase):
    """Esquema de creación; el token se genera en el backend y el estado se calcula solo."""
    pass

class ServidorResponse(ServidorBase):
    """
    Esquema de respuesta para listados. No incluye token_auth: en BD solo se guarda
    su hash y no tiene sentido exponerlo. Los usuarios con acceso se devuelven en
    formato resumido (sin webhooks, que son secretos de cada usuario).
    """
    id: UUID

    # CPU, RAM y disco en %, red en ms
    umbral_cpu: float | None = 90.0
    umbral_ram: float | None = 90.0
    umbral_disco: float | None = 90.0
    umbral_red: float | None = 500.0

    usuarios_con_acceso: List[UsuarioResumen] = []

    model_config = ConfigDict(from_attributes=True)

class ServidorCreadoResponse(ServidorResponse):
    """Respuesta exclusiva del alta: incluye el token en claro, que solo se muestra esta vez."""
    token_auth: str

class TokenRegeneradoResponse(BaseModel):
    """El token nuevo en claro: igual que en el alta, solo se muestra esta vez."""
    token_auth: str

class UmbralesUpdate(BaseModel):
    umbral_cpu: float = Field(gt=0, le=100)
    umbral_ram: float = Field(gt=0, le=100)
    umbral_disco: float = Field(gt=0, le=100)
    umbral_red: float = Field(gt=0)

class ServidorUpdate(BaseModel):
    nombre: str = Field(min_length=1, max_length=100)

class AsignarUsuariosRequest(BaseModel):
    usuario_ids: List[UUID]

class MensajeResponse(BaseModel):
    mensaje: str
