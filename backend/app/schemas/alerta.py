from typing import Optional
from uuid import UUID

from pydantic import BaseModel

from app.core.tiempo import FechaUTC


class AlertaResponse(BaseModel):
    id: int
    servidor_id: UUID
    servidor_nombre: str
    # Qué problema es: cpu, ram, disco, red, conexion o servicio:<origen>:<nombre>
    clave: str
    tipo: str  # umbral, anomalia, servicio o conexion
    gravedad: str  # aviso o critico
    estado: str  # activa o resuelta
    mensaje: str
    valor: Optional[float] = None
    limite: Optional[float] = None
    tiempo: FechaUTC  # Cuándo empezó el problema
    ultima_vez: Optional[FechaUTC] = None
    resuelta_en: Optional[FechaUTC] = None
    resolucion: Optional[str] = None  # automatica, manual, sin_vigilancia o migracion
    reconocida_por: Optional[str] = None  # Email de quien la reconoció
    reconocida_en: Optional[FechaUTC] = None
    silenciada: bool = False
