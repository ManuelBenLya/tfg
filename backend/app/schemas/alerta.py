from uuid import UUID

from pydantic import BaseModel

from app.core.tiempo import FechaUTC


class AlertaResponse(BaseModel):
    id: int
    servidor_id: UUID
    # Antes el panel solo podía mostrar el UUID del servidor
    servidor_nombre: str
    mensaje: str
    leida: bool
    tiempo: FechaUTC
