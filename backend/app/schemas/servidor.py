from pydantic import BaseModel, ConfigDict, Field, model_validator
from typing import List, Literal, Optional
from uuid import UUID
from app.core.tiempo import FechaUTC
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

    # Reglas de alerta. CPU, RAM y disco en %, red en ms. Los umbral_* son los límites críticos.
    umbral_cpu: float | None = 95.0
    umbral_ram: float | None = 95.0
    umbral_disco: float | None = 95.0
    umbral_red: float | None = 1000.0
    aviso_cpu: float | None = 80.0
    aviso_ram: float | None = 85.0
    aviso_disco: float | None = 85.0
    aviso_red: float | None = 300.0
    alerta_duracion_min: int = 5
    alerta_desconexion: bool = True
    silenciado_hasta: Optional[FechaUTC] = None
    anomalias_activas: bool = True
    sensibilidad: str = "media"

    usuarios_con_acceso: List[UsuarioResumen] = []

    model_config = ConfigDict(from_attributes=True)

class ServidorCreadoResponse(ServidorResponse):
    """Respuesta exclusiva del alta: incluye el token en claro, que solo se muestra esta vez."""
    token_auth: str

class TokenRegeneradoResponse(BaseModel):
    """El token nuevo en claro: igual que en el alta, solo se muestra esta vez."""
    token_auth: str

class UmbralesUpdate(BaseModel):
    """Forma anterior de cambiar las reglas: solo los límites críticos."""
    umbral_cpu: float = Field(gt=0, le=100)
    umbral_ram: float = Field(gt=0, le=100)
    umbral_disco: float = Field(gt=0, le=100)
    umbral_red: float = Field(gt=0)

class ReglasAlertaUpdate(UmbralesUpdate):
    """Límites de aviso y críticos de cada métrica, duración y alerta de desconexión."""
    aviso_cpu: float = Field(gt=0, le=100)
    aviso_ram: float = Field(gt=0, le=100)
    aviso_disco: float = Field(gt=0, le=100)
    aviso_red: float = Field(gt=0)
    alerta_duracion_min: int = Field(ge=1, le=60)
    alerta_desconexion: bool = True
    # Umbrales dinámicos. Sin indicar, se mantiene lo que tenga el servidor
    anomalias_activas: Optional[bool] = None
    sensibilidad: Optional[Literal["baja", "media", "alta"]] = None

    @model_validator(mode="after")
    def aviso_no_supera_al_critico(self):
        for metrica, nombre in (("cpu", "CPU"), ("ram", "RAM"), ("disco", "disco"), ("red", "latencia")):
            if getattr(self, f"aviso_{metrica}") > getattr(self, f"umbral_{metrica}"):
                raise ValueError(f"El límite de aviso de {nombre} no puede ser mayor que el crítico")
        return self

class SilenciarRequest(BaseModel):
    """Minutos de mantenimiento (como mucho una semana); 0 quita el silencio."""
    minutos: int = Field(ge=0, le=7 * 24 * 60)

class SilencioResponse(BaseModel):
    mensaje: str
    silenciado_hasta: Optional[FechaUTC] = None

class FranjaLineaBase(BaseModel):
    """Lo normal de una métrica en una franja horaria y si se usa para detectar anomalías."""
    metrica: str
    franja: int
    descripcion: str
    estado: str  # aprendiendo, irregular, cubierta o lista
    q05: float
    q50: float
    q95: float
    limite: float
    muestras: int
    dias: int

class ResumenLineaBase(BaseModel):
    """Cuántas de las 48 franjas de una métrica están en cada estado."""
    metrica: str
    lista: int = 0
    aprendiendo: int = 0
    irregular: int = 0
    cubierta: int = 0

class LineaBaseResponse(BaseModel):
    anomalias_activas: bool
    sensibilidad: str
    calculada_en: Optional[FechaUTC] = None
    muestras_minimas: int
    dias_minimos: int
    franja_actual: int
    descripcion_franja_actual: str
    actual: List[FranjaLineaBase]  # la franja de ahora, una por métrica con datos
    resumen: List[ResumenLineaBase]

class ServidorUpdate(BaseModel):
    nombre: str = Field(min_length=1, max_length=100)

class AsignarUsuariosRequest(BaseModel):
    usuario_ids: List[UUID]

class MensajeResponse(BaseModel):
    mensaje: str
