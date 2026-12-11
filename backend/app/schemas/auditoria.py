from typing import Any, Optional

from pydantic import BaseModel

from app.core.tiempo import FechaUTC


class CambioAuditoria(BaseModel):
    campo: str
    antes: Any = None
    despues: Any = None


class RegistroAuditoriaResponse(BaseModel):
    id: int
    momento: FechaUTC
    usuario_email: Optional[str] = None
    categoria: str
    accion: str
    accion_texto: str
    objetivo_tipo: Optional[str] = None
    objetivo_id: Optional[str] = None
    objetivo_nombre: Optional[str] = None
    detalle: str
    cambios: Optional[list[CambioAuditoria]] = None
    ip: Optional[str] = None


class PaginaAuditoria(BaseModel):
    total: int
    registros: list[RegistroAuditoriaResponse]
