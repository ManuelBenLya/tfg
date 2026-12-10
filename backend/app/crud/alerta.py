"""
Ciclo de vida de las alertas, común a todas sus fuentes (métricas, anomalías, servicios y
desconexión del agente).

Una alerta es un problema con principio y fin, identificado por su clave ("cpu", "conexion",
"servicio:docker:web"...). Solo puede haber una activa por servidor y clave (lo garantiza un
índice único parcial). Mientras dura puede subir de aviso a crítico, nunca bajar. Se resuelve
sola cuando el problema desaparece o la resuelve alguien a mano.

Estas funciones no confirman la transacción: lo hace quien las llama. Devuelven el evento que
hay que notificar (ver app/services/notificador.py).
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from app.core.tiempo import a_utc, ahora_utc
from app.models.models import Alerta, Servidor, Usuario

ORDEN_GRAVEDAD = {"aviso": 1, "critico": 2}


@dataclass
class EventoAlerta:
    """Lo que se notifica de una alerta: que se abre, que sube a crítico o que se resuelve."""
    tipo: str  # nueva, escalada o resuelta
    gravedad: str  # aviso o critico
    texto: str

    @property
    def etiqueta(self) -> str:
        if self.tipo == "resuelta":
            return "RESUELTA"
        return "CRÍTICO" if self.gravedad == "critico" else "AVISO"

    @property
    def linea(self) -> str:
        sube = " (sube de aviso a crítico)" if self.tipo == "escalada" else ""
        return f"[{self.etiqueta}] {self.texto}{sube}"


def servidor_silenciado(servidor: Servidor, ahora: Optional[datetime] = None) -> bool:
    """¿Está el servidor en mantenimiento? Sus alertas se registran pero no se notifican."""
    if servidor.silenciado_hasta is None:
        return False
    return a_utc(servidor.silenciado_hasta) > (ahora or ahora_utc())


def texto_duracion(desde: datetime, hasta: datetime) -> str:
    """'menos de 1 min', '23 min', '2 h 5 min', '3 d 4 h'."""
    minutos = int((a_utc(hasta) - a_utc(desde)).total_seconds() // 60)
    if minutos < 1:
        return "menos de 1 min"
    if minutos < 60:
        return f"{minutos} min"
    horas, minutos = divmod(minutos, 60)
    if horas < 24:
        return f"{horas} h {minutos} min" if minutos else f"{horas} h"
    dias, horas = divmod(horas, 24)
    return f"{dias} d {horas} h" if horas else f"{dias} d"


def sube(actual: str, nueva: str) -> bool:
    return ORDEN_GRAVEDAD.get(nueva, 0) > ORDEN_GRAVEDAD.get(actual, 0)


def activas(db: Session, servidor_id, prefijo: Optional[str] = None) -> dict[str, Alerta]:
    """Alertas activas del servidor por clave (opcionalmente, solo las de claves con ese prefijo)."""
    consulta = db.query(Alerta).filter(Alerta.servidor_id == servidor_id, Alerta.estado == "activa")
    if prefijo:
        consulta = consulta.filter(Alerta.clave.startswith(prefijo, autoescape=True))
    return {alerta.clave: alerta for alerta in consulta}


def resuelta_a_mano_desde(db: Session, servidor_id, clave: str, desde: datetime) -> bool:
    """
    ¿Alguien resolvió a mano una alerta de esta clave después de `desde`? Si el problema sigue,
    no se reabre al instante: tiene que volver a cumplirse durante toda la ventana.
    """
    return (
        db.query(Alerta.id)
        .filter(
            Alerta.servidor_id == servidor_id,
            Alerta.clave == clave,
            Alerta.resolucion == "manual",
            Alerta.resuelta_en > a_utc(desde),
        )
        .first()
        is not None
    )


def abrir(
    db: Session,
    servidor: Servidor,
    *,
    clave: str,
    tipo: str,
    gravedad: str,
    mensaje: str,
    valor: Optional[float] = None,
    limite: Optional[float] = None,
    desde: Optional[datetime] = None,
    ahora: Optional[datetime] = None,
) -> tuple[Alerta, EventoAlerta]:
    """Abre una alerta. `desde` es cuándo empezó el problema (por defecto, ahora)."""
    ahora = ahora or ahora_utc()
    alerta = Alerta(
        servidor_id=servidor.id,
        clave=clave,
        tipo=tipo,
        gravedad=gravedad,
        estado="activa",
        mensaje=mensaje,
        valor=valor,
        limite=limite,
        tiempo=a_utc(desde or ahora),
        ultima_vez=ahora,
        silenciada=servidor_silenciado(servidor, ahora),
    )
    db.add(alerta)
    return alerta, EventoAlerta("nueva", gravedad, mensaje)


def escalar(
    alerta: Alerta,
    *,
    gravedad: str,
    mensaje: str,
    valor: Optional[float] = None,
    limite: Optional[float] = None,
    ahora: Optional[datetime] = None,
) -> EventoAlerta:
    """Sube la gravedad de una alerta activa (de aviso a crítico)."""
    alerta.gravedad = gravedad
    alerta.mensaje = mensaje
    alerta.valor = valor
    alerta.limite = limite
    alerta.ultima_vez = ahora or ahora_utc()
    return EventoAlerta("escalada", gravedad, mensaje)


def resolver(
    alerta: Alerta,
    *,
    texto: str,
    resolucion: str = "automatica",
    ahora: Optional[datetime] = None,
) -> EventoAlerta:
    """Resuelve una alerta activa. `texto` describe la recuperación para la notificación."""
    ahora = ahora or ahora_utc()
    alerta.estado = "resuelta"
    alerta.resolucion = resolucion
    alerta.resuelta_en = ahora
    duracion = texto_duracion(alerta.tiempo or ahora, ahora)
    return EventoAlerta("resuelta", alerta.gravedad, f"{texto} (duró {duracion})")


def reconocer(alerta: Alerta, usuario: Usuario, ahora: Optional[datetime] = None) -> None:
    """'Lo estoy mirando': queda constancia de quién y cuándo. No la cierra."""
    if alerta.reconocida_en is None:
        alerta.reconocida_por_id = usuario.id
        alerta.reconocida_por_email = usuario.email
        alerta.reconocida_en = ahora or ahora_utc()
