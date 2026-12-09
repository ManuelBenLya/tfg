from pydantic import BaseModel, ConfigDict
from typing import List
from uuid import UUID
from app.schemas.usuario import UsuarioResumen


class ServidorBase(BaseModel):
    nombre: str
    ip_direccion: str
    estado: str = "activo"

class ServidorCreate(ServidorBase):
    """Esquema de creación; el token se genera automáticamente en el backend."""
    pass

class ServidorResponse(ServidorBase):
    """
    Esquema de respuesta para listados. No incluye token_auth: en BD solo se guarda
    su hash y no tiene sentido exponerlo. Los usuarios con acceso se devuelven en
    formato resumido (sin webhooks, que son secretos de cada usuario).
    """
    id: UUID

    umbral_cpu: float | None = 90.0
    umbral_ram: float | None = 16000.0
    umbral_disco: float | None = 90.0
    umbral_red: float | None = 500.0

    usuarios_con_acceso: List[UsuarioResumen] = []

    model_config = ConfigDict(from_attributes=True)

class ServidorCreadoResponse(ServidorResponse):
    """Respuesta exclusiva del alta: incluye el token en claro, que solo se muestra esta vez."""
    token_auth: str

class UmbralesUpdate(BaseModel):
    umbral_cpu: float
    umbral_ram: float
    umbral_disco: float
    umbral_red: float

class ServidorUpdate(BaseModel):
    nombre: str

class AsignarUsuariosRequest(BaseModel):
    usuario_ids: List[UUID]

class MensajeResponse(BaseModel):
    mensaje: str
