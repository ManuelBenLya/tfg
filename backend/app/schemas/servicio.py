from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.core.tiempo import FechaUTC

# Estados que envía el agente, ya normalizados (systemd y Windows usan nombres distintos)
EstadoAgente = Literal["activo", "detenido", "fallido", "iniciando", "deteniendo", "recargando", "pausado"]
# El backend añade "no_encontrado" cuando un servicio vigilado deja de aparecer en el informe
EstadoServicio = Literal["activo", "detenido", "fallido", "iniciando", "deteniendo", "recargando", "pausado", "no_encontrado"]
Arranque = Literal["automatico", "manual", "deshabilitado"]

MAX_SERVICIOS_INFORME = 5000
MAX_VIGILADOS_POR_SERVIDOR = 100


class ServicioReportado(BaseModel):
    """Un servicio del sistema tal y como lo informa el agente."""
    nombre: str = Field(min_length=1, max_length=255)
    descripcion: Optional[str] = None
    estado: EstadoAgente
    arranque: Optional[Arranque] = None

    @field_validator("descripcion", mode="before")
    @classmethod
    def recortar_descripcion(cls, valor):
        # Algunas descripciones de Windows son muy largas: se recortan en lugar de rechazar el informe
        if isinstance(valor, str):
            valor = valor.strip()[:500]
            return valor or None
        return valor


class InformeServicios(BaseModel):
    servicios: list[ServicioReportado] = Field(max_length=MAX_SERVICIOS_INFORME)


class ServicioDisponible(BaseModel):
    nombre: str
    descripcion: Optional[str] = None
    estado: EstadoAgente
    arranque: Optional[Arranque] = None
    vigilado: bool


class ServicioVigiladoResponse(BaseModel):
    id: int
    servidor_id: UUID
    servidor_nombre: str
    nombre: str
    descripcion: Optional[str] = None
    estado: Optional[EstadoServicio] = None
    arranque: Optional[Arranque] = None
    actualizado: Optional[FechaUTC] = None
    cambio_estado: Optional[FechaUTC] = None


class ServiciosServidorResponse(BaseModel):
    # Momento del último informe del agente; None si todavía no ha enviado ninguno
    actualizado: Optional[FechaUTC] = None
    disponibles: list[ServicioDisponible]
    vigilados: list[ServicioVigiladoResponse]


class VigiladosUpdate(BaseModel):
    nombres: list[str] = Field(max_length=MAX_VIGILADOS_POR_SERVIDOR)

    @field_validator("nombres")
    @classmethod
    def limpiar(cls, nombres: list[str]) -> list[str]:
        limpios = list(dict.fromkeys(n.strip() for n in nombres if n and n.strip()))
        if any(len(n) > 255 for n in limpios):
            raise ValueError("El nombre de un servicio no puede superar los 255 caracteres.")
        return limpios
