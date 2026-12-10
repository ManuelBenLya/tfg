from typing import Literal, Optional
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.tiempo import FechaUTC

# De dónde sale cada servicio: unidades de systemd o servicios de Windows ("sistema"),
# contenedores o proyectos de Compose ("docker"), workloads de un clúster ("kubernetes") y
# comprobaciones HTTP que define el administrador y ejecuta el agente ("http")
Origen = Literal["sistema", "docker", "kubernetes", "http"]
ORIGENES: tuple[str, ...] = ("sistema", "docker", "kubernetes", "http")

# Estados que envía el agente, ya normalizados. "degradado": funciona a medias (réplicas 2/3,
# contenedor con healthcheck fallido, respuesta HTTP demasiado lenta)
EstadoAgente = Literal["activo", "degradado", "detenido", "fallido", "iniciando", "deteniendo", "recargando", "pausado"]
# El backend añade "no_encontrado" cuando un servicio vigilado deja de aparecer en el informe
EstadoServicio = Literal[
    "activo", "degradado", "detenido", "fallido", "iniciando", "deteniendo", "recargando", "pausado", "no_encontrado"
]
Arranque = Literal["automatico", "manual", "deshabilitado"]
Accion = Literal["reiniciar", "parar", "arrancar"]

MAX_SERVICIOS_INFORME = 5000
MAX_VIGILADOS_POR_SERVIDOR = 100
MAX_CLAVES_DETALLE = 12


def _limpiar_detalle(valor):
    """
    El detalle (imagen, réplicas, reinicios, código HTTP...) es informativo: se queda solo con
    valores sencillos y recorta lo demás, en lugar de rechazar el informe entero.
    """
    if not isinstance(valor, dict):
        return None
    limpio = {}
    for clave, dato in list(valor.items())[:MAX_CLAVES_DETALLE]:
        if not isinstance(clave, str) or not clave or len(clave) > 40:
            continue
        if isinstance(dato, str):
            dato = dato[:200]
        elif isinstance(dato, float):
            dato = round(dato, 2)
        elif not (dato is None or isinstance(dato, (bool, int))):
            continue
        limpio[clave] = dato
    return limpio or None


class ServicioReportado(BaseModel):
    """Un servicio tal y como lo informa el agente."""
    origen: Origen = "sistema"  # Los agentes 1.2 no envían el origen: son servicios del sistema
    nombre: str = Field(min_length=1, max_length=255)
    descripcion: Optional[str] = None
    estado: EstadoAgente
    arranque: Optional[Arranque] = None
    detalle: Optional[dict] = None
    # Acciones que el agente puede ejecutar sobre este servicio (vacío si no las tiene activadas)
    acciones: list[Accion] = Field(default_factory=list, max_length=3)

    @field_validator("descripcion", mode="before")
    @classmethod
    def recortar_descripcion(cls, valor):
        # Algunas descripciones de Windows son muy largas: se recortan en lugar de rechazar el informe
        if isinstance(valor, str):
            valor = valor.strip()[:500]
            return valor or None
        return valor

    @field_validator("detalle", mode="before")
    @classmethod
    def limpiar_detalle(cls, valor):
        return _limpiar_detalle(valor)

    @field_validator("acciones")
    @classmethod
    def sin_repetidas(cls, acciones: list[str]) -> list[str]:
        return list(dict.fromkeys(acciones))


class InformeServicios(BaseModel):
    servicios: list[ServicioReportado] = Field(max_length=MAX_SERVICIOS_INFORME)
    # Orígenes que el agente ha podido leer en este informe. Los vigilados de un origen que no
    # aparece aquí (p. ej. Docker sin permisos este minuto) conservan su último estado en lugar de
    # pasar a "no encontrado". Los agentes 1.2 no lo envían: solo informan del sistema.
    origenes: list[Origen] = Field(default_factory=lambda: ["sistema"], max_length=len(ORIGENES))


class ServicioDisponible(BaseModel):
    origen: Origen = "sistema"
    nombre: str
    descripcion: Optional[str] = None
    estado: EstadoAgente
    arranque: Optional[Arranque] = None
    detalle: Optional[dict] = None
    acciones: list[Accion] = Field(default_factory=list)
    vigilado: bool


class ServicioVigiladoResponse(BaseModel):
    id: int
    servidor_id: UUID
    servidor_nombre: str
    origen: Origen = "sistema"
    nombre: str
    descripcion: Optional[str] = None
    estado: Optional[EstadoServicio] = None
    detalle: Optional[dict] = None
    # Acciones que el agente admite ahora mismo sobre este servicio (según su último informe)
    acciones: list[Accion] = Field(default_factory=list)
    arranque: Optional[Arranque] = None
    actualizado: Optional[FechaUTC] = None
    cambio_estado: Optional[FechaUTC] = None


class ServiciosServidorResponse(BaseModel):
    # Momento del último informe del agente; None si todavía no ha enviado ninguno
    actualizado: Optional[FechaUTC] = None
    disponibles: list[ServicioDisponible]
    vigilados: list[ServicioVigiladoResponse]


class ServicioRef(BaseModel):
    origen: Origen = "sistema"
    nombre: str = Field(min_length=1, max_length=255)

    @field_validator("nombre")
    @classmethod
    def sin_espacios(cls, nombre: str) -> str:
        nombre = nombre.strip()
        if not nombre:
            raise ValueError("El nombre del servicio no puede estar vacío.")
        return nombre


class VigiladosUpdate(BaseModel):
    servicios: list[ServicioRef] = Field(default_factory=list, max_length=MAX_VIGILADOS_POR_SERVIDOR)
    # Formato anterior (solo servicios del sistema), aceptado por compatibilidad
    nombres: Optional[list[str]] = Field(default=None, max_length=MAX_VIGILADOS_POR_SERVIDOR)

    @model_validator(mode="after")
    def unir(self):
        refs = list(self.servicios)
        for nombre in self.nombres or []:
            if nombre and nombre.strip():
                if len(nombre.strip()) > 255:
                    raise ValueError("El nombre de un servicio no puede superar los 255 caracteres.")
                refs.append(ServicioRef(nombre=nombre))
        unicos = list(dict.fromkeys((r.origen, r.nombre) for r in refs))
        if len(unicos) > MAX_VIGILADOS_POR_SERVIDOR:
            raise ValueError(f"Se pueden vigilar como mucho {MAX_VIGILADOS_POR_SERVIDOR} servicios por servidor.")
        self.servicios = [ServicioRef(origen=o, nombre=n) for o, n in unicos]
        self.nombres = None
        return self


# -------------------------------------------------------------------
# Comprobaciones HTTP
# -------------------------------------------------------------------
MAX_COMPROBACIONES_POR_SERVIDOR = 20


class ComprobacionBase(BaseModel):
    nombre: str = Field(min_length=1, max_length=100)
    url: str = Field(min_length=8, max_length=500)
    # Código exacto que debe devolver; vacío = cualquier respuesta 2xx o 3xx
    codigo_esperado: Optional[int] = Field(default=None, ge=100, le=599)
    # Por encima de esta latencia la comprobación queda "degradada"; vacío = sin límite
    latencia_max_ms: Optional[int] = Field(default=None, ge=1, le=60000)

    @field_validator("nombre")
    @classmethod
    def limpiar_nombre(cls, nombre: str) -> str:
        nombre = " ".join(nombre.split())
        if not nombre:
            raise ValueError("El nombre no puede estar vacío.")
        return nombre

    @field_validator("url")
    @classmethod
    def validar_url(cls, url: str) -> str:
        url = url.strip()
        partes = urlsplit(url)
        if partes.scheme not in ("http", "https") or not partes.hostname:
            raise ValueError("La URL debe empezar por http:// o https:// e incluir un servidor.")
        if partes.username or partes.password:
            raise ValueError("No incluyas usuario ni contraseña en la URL.")
        return url


class ComprobacionCrear(ComprobacionBase):
    pass


class ComprobacionResponse(ComprobacionBase):
    id: int
    servidor_id: UUID

    model_config = {"from_attributes": True}


class ComprobacionAgente(BaseModel):
    """Lo que necesita el agente para ejecutar una comprobación."""
    nombre: str
    url: str
    codigo_esperado: Optional[int] = None
    latencia_max_ms: Optional[int] = None

    model_config = {"from_attributes": True}


# -------------------------------------------------------------------
# Acciones remotas (reiniciar, parar, arrancar)
# -------------------------------------------------------------------
EstadoAccion = Literal["pendiente", "enviada", "completada", "fallida", "caducada"]


class AccionCrear(BaseModel):
    origen: Origen
    nombre: str = Field(min_length=1, max_length=255)
    accion: Accion


class AccionResponse(BaseModel):
    id: int
    servidor_id: UUID
    servidor_nombre: str
    origen: Origen
    nombre: str
    accion: Accion
    estado: EstadoAccion
    resultado: Optional[str] = None
    usuario_email: Optional[str] = None
    creada: FechaUTC
    enviada: Optional[FechaUTC] = None
    terminada: Optional[FechaUTC] = None


class ResultadoAccion(BaseModel):
    estado: Literal["completada", "fallida"]
    resultado: Optional[str] = None

    @field_validator("resultado", mode="before")
    @classmethod
    def recortar(cls, valor):
        if isinstance(valor, str):
            return valor.strip()[:500] or None
        return valor
