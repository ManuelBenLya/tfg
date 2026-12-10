"""
Servicios del sistema (unidades de systemd o servicios de Windows).

El agente envía cada minuto la lista completa de servicios del equipo. De esa lista se guarda
solo la foto más reciente (para poder elegir qué vigilar) y se actualiza el estado de los
servicios vigilados. Cuando uno vigilado PASA a fallido, detenido o deja de existir se crea
una alerta; mientras siga así no se repite.
"""
from datetime import timedelta
from typing import Optional

from sqlalchemy.orm import Session

from app.core.tiempo import a_utc, a_utc_sin_zona, ahora_utc
from app.crud.servidor import query_servidores_visibles
from app.models.models import Alerta, ServicioVigilado, Servidor, Usuario
from app.schemas.servicio import ServicioReportado

ESTADOS_PROBLEMA = {"fallido", "detenido", "no_encontrado"}
ESTADOS_TRANSICION = {"iniciando", "deteniendo", "recargando", "pausado"}

# Un servicio que se reinicia en bucle no debe generar una alerta por minuto
VENTANA_DEBOUNCE = timedelta(minutes=15)

PREFIJO_ALERTA = "Servicio vigilado"
DESCRIPCION_ESTADO = {
    "fallido": "ha fallado",
    "detenido": "se ha detenido",
    "no_encontrado": "ya no existe en el servidor",
}


def mensaje_alerta(nombre: str, estado: str, anterior: Optional[str]) -> str:
    mensaje = f"{PREFIJO_ALERTA} {nombre} {DESCRIPCION_ESTADO[estado]}"
    if anterior:
        mensaje += f" (antes: {anterior})"
    return mensaje


def _prioridad(estado: Optional[str]) -> int:
    """Orden de los listados: primero lo que requiere atención."""
    if estado in ESTADOS_PROBLEMA:
        return 0
    if estado in ESTADOS_TRANSICION:
        return 1
    if estado is None:
        return 2
    return 3


def _ordenar(vigilados: list[ServicioVigilado]) -> list[ServicioVigilado]:
    return sorted(vigilados, key=lambda v: (_prioridad(v.estado), v.servidor.nombre.lower(), v.nombre.lower()))


def _alerta_reciente(db: Session, servidor_id, nombre: str) -> bool:
    ultima = (
        db.query(Alerta)
        .filter(
            Alerta.servidor_id == servidor_id,
            # autoescape: los nombres de servicio pueden contener "_" o "%" (comodines de LIKE)
            Alerta.mensaje.startswith(f"{PREFIJO_ALERTA} {nombre} ", autoescape=True),
        )
        .order_by(Alerta.tiempo.desc())
        .first()
    )
    if not ultima or ultima.tiempo is None:
        return False
    return ahora_utc() - a_utc(ultima.tiempo) < VENTANA_DEBOUNCE


def registrar_informe(db: Session, servidor: Servidor, servicios: list[ServicioReportado]) -> list[str]:
    """Guarda el informe del agente y devuelve los mensajes de las alertas nuevas."""
    ahora = a_utc_sin_zona(ahora_utc())
    informados = {s.nombre: s for s in servicios}

    servidor.servicios_json = [s.model_dump() for s in sorted(servicios, key=lambda s: s.nombre.lower())]
    servidor.servicios_actualizado = ahora

    nuevas = []
    for vigilado in servidor.servicios_vigilados:
        informado = informados.get(vigilado.nombre)
        estado = informado.estado if informado else "no_encontrado"
        if informado:
            vigilado.descripcion = informado.descripcion
            vigilado.arranque = informado.arranque

        anterior = vigilado.estado
        if estado != anterior:
            vigilado.cambio_estado = ahora
            empeora = estado in ESTADOS_PROBLEMA and anterior not in ESTADOS_PROBLEMA
            if empeora and not _alerta_reciente(db, servidor.id, vigilado.nombre):
                nuevas.append(Alerta(servidor_id=servidor.id, mensaje=mensaje_alerta(vigilado.nombre, estado, anterior), leida=False))
        vigilado.estado = estado
        vigilado.actualizado = ahora

    if nuevas:
        db.add_all(nuevas)
    db.commit()
    return [alerta.mensaje for alerta in nuevas]


def _respuesta_vigilado(vigilado: ServicioVigilado) -> dict:
    return {
        "id": vigilado.id,
        "servidor_id": vigilado.servidor_id,
        "servidor_nombre": vigilado.servidor.nombre,
        "nombre": vigilado.nombre,
        "descripcion": vigilado.descripcion,
        "estado": vigilado.estado,
        "arranque": vigilado.arranque,
        "actualizado": vigilado.actualizado,
        "cambio_estado": vigilado.cambio_estado,
    }


def servicios_de_servidor(servidor: Servidor) -> dict:
    """Lista completa del último informe (marcando los vigilados) y los vigilados con su estado."""
    vigilados = _ordenar(list(servidor.servicios_vigilados))
    nombres_vigilados = {v.nombre for v in vigilados}
    disponibles = [
        {**servicio, "vigilado": servicio["nombre"] in nombres_vigilados}
        for servicio in (servidor.servicios_json or [])
    ]
    return {
        "actualizado": servidor.servicios_actualizado,
        "disponibles": disponibles,
        "vigilados": [_respuesta_vigilado(v) for v in vigilados],
    }


def actualizar_vigilados(db: Session, servidor: Servidor, nombres: list[str]) -> dict:
    """
    Sustituye la lista de servicios vigilados. Los que ya se vigilaban conservan su historial
    de estado; los nuevos toman el estado de la última foto del agente (sin generar alerta: el
    administrador ya ve su estado al elegirlos).
    """
    actuales = {v.nombre: v for v in servidor.servicios_vigilados}
    for nombre, vigilado in actuales.items():
        if nombre not in nombres:
            db.delete(vigilado)

    foto = {s["nombre"]: s for s in (servidor.servicios_json or [])}
    for nombre in nombres:
        if nombre in actuales:
            continue
        servicio = foto.get(nombre)
        db.add(ServicioVigilado(
            servidor_id=servidor.id,
            nombre=nombre,
            descripcion=servicio.get("descripcion") if servicio else None,
            estado=servicio["estado"] if servicio else None,
            arranque=servicio.get("arranque") if servicio else None,
            actualizado=servidor.servicios_actualizado if servicio else None,
        ))
    db.commit()
    db.refresh(servidor)
    return servicios_de_servidor(servidor)


def vigilados_visibles(db: Session, usuario: Usuario, servidor_id=None) -> list[dict]:
    """Servicios vigilados de los servidores que el usuario puede ver, primero los que fallan."""
    servidores = query_servidores_visibles(db, usuario).with_entities(Servidor.id)
    consulta = db.query(ServicioVigilado).filter(ServicioVigilado.servidor_id.in_(servidores))
    if servidor_id is not None:
        consulta = consulta.filter(ServicioVigilado.servidor_id == servidor_id)
    return [_respuesta_vigilado(v) for v in _ordenar(consulta.all())]
