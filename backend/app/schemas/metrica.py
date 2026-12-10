from pydantic import BaseModel, ConfigDict, Field
from datetime import datetime
from typing import Optional
from uuid import UUID

from app.core.tiempo import FechaUTC


class MetricaCreate(BaseModel):
    """Lectura enviada por el agente. Los porcentajes se validan en el rango 0-100."""
    cpu_usage_pct: float = Field(ge=0, le=100)
    ram_usage_mb: float = Field(ge=0)
    # Opcional para seguir aceptando agentes antiguos; sin él no se puede calcular el % de RAM
    ram_total_mb: Optional[float] = Field(default=None, gt=0)
    disk_usage_pct: float = Field(ge=0, le=100)
    disk_os_gb: Optional[float] = 0.0
    disk_db_gb: Optional[float] = 0.0
    disk_logs_gb: Optional[float] = 0.0
    disk_free_gb: Optional[float] = 0.0
    # None = no se pudo medir (p. ej. el ping falló). Antes se enviaba 0, que parecía una red perfecta.
    network_latency_ms: Optional[float] = Field(default=None, ge=0)
    discos_json: Optional[list] = None
    # None indica que el backend debe generar el timestamp en UTC. El agente solo lo envía
    # al reenviar lecturas que guardó mientras el backend no respondía.
    tiempo: datetime | None = None


class MetricaResponse(MetricaCreate):
    servidor_id: UUID
    tiempo: FechaUTC
    ram_usage_pct: Optional[float] = None

    model_config = ConfigDict(from_attributes=True)


class PuntoSerie(BaseModel):
    """Un punto de la serie agregada que dibujan las gráficas: la media de un intervalo."""
    tiempo: FechaUTC
    cpu_usage_pct: Optional[float] = None
    ram_usage_mb: Optional[float] = None
    ram_usage_pct: Optional[float] = None
    disk_usage_pct: Optional[float] = None
    network_latency_ms: Optional[float] = None
    muestras: int
    # Banda de lo normal para la hora (umbrales dinámicos), solo con un servidor seleccionado
    # y si esa franja ya se usa para detectar anomalías: de q05 al límite
    banda_cpu_min: Optional[float] = None
    banda_cpu_max: Optional[float] = None
    banda_ram_min: Optional[float] = None
    banda_ram_max: Optional[float] = None
    banda_red_min: Optional[float] = None
    banda_red_max: Optional[float] = None


class SerieMetricas(BaseModel):
    rango: str
    intervalo_segundos: int
    puntos: list[PuntoSerie]
