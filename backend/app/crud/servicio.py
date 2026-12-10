"""
Servicios de un servidor: del sistema (systemd o Windows), contenedores de Docker, workloads de
Kubernetes y comprobaciones HTTP. Cada uno se identifica por su origen y su nombre.

El agente envía cada minuto la lista completa. De esa lista se guarda solo la foto más reciente
(para poder elegir qué vigilar) y se actualiza el estado de los servicios vigilados. Cuando uno
vigilado PASA a un estado con problemas se crea una alerta; mientras siga así no se repite.
"""
from datetime import timedelta
from typing import Iterable, Optional

from sqlalchemy.orm import Session

from app.core.tiempo import a_utc, a_utc_sin_zona, ahora_utc
from app.crud.servidor import query_servidores_visibles
from app.models.models import AccionServicio, Alerta, ServicioVigilado, Servidor, Usuario
from app.schemas.servicio import ServicioRef, ServicioReportado

ESTADOS_PROBLEMA = {"fallido", "degradado", "detenido", "no_encontrado"}
# Dentro de los problemas, "degradado" es el leve: pasar de degradado a caído también avisa
ESTADOS_GRAVES = ESTADOS_PROBLEMA - {"degradado"}
ESTADOS_TRANSICION = {"iniciando", "deteniendo", "recargando", "pausado"}

# Un servicio que se reinicia en bucle no debe generar una alerta por minuto
VENTANA_DEBOUNCE = timedelta(minutes=15)
# Si un administrador lo ha parado desde el panel hace poco, que esté parado no es una alerta
VENTANA_PARADA_INTENCIONADA = timedelta(minutes=10)

PREFIJO_ALERTA = "Servicio vigilado"
DESCRIPCION_ESTADO = {
    "fallido": "ha fallado",
    "degradado": "está degradado",
    "detenido": "se ha detenido",
    "no_encontrado": "ya no existe en el servidor",
}

Clave = tuple[str, str]  # (origen, nombre)


def clave(origen: Optional[str], nombre: str) -> Clave:
    return (origen or "sistema", nombre)


def etiqueta(origen: str, nombre: str) -> str:
    """Nombre en los mensajes. Los del sistema van sin prefijo, como antes de existir los orígenes."""
    return nombre if origen == "sistema" else f"[{origen}] {nombre}"


def mensaje_alerta(origen: str, nombre: str, estado: str, anterior: Optional[str]) -> str:
    mensaje = f"{PREFIJO_ALERTA} {etiqueta(origen, nombre)} {DESCRIPCION_ESTADO[estado]}"
    if anterior:
        mensaje += f" (antes: {anterior})"
    return mensaje


def _prioridad(estado: Optional[str]) -> int:
    """Orden de los listados: primero lo que requiere atención."""
    if estado in ESTADOS_GRAVES:
        return 0
    if estado == "degradado":
        return 1
    if estado in ESTADOS_TRANSICION:
        return 2
    if estado is None:
        return 3
    return 4


def _ordenar(vigilados: list[ServicioVigilado]) -> list[ServicioVigilado]:
    return sorted(vigilados, key=lambda v: (_prioridad(v.estado), v.servidor.nombre.lower(), v.origen, v.nombre.lower()))


def _alerta_reciente(db: Session, servidor_id, origen: str, nombre: str, estado: str) -> bool:
    """¿Se avisó ya de este mismo problema de este servicio hace poco?"""
    inicio = f"{PREFIJO_ALERTA} {etiqueta(origen, nombre)} {DESCRIPCION_ESTADO[estado]}"
    ultima = (
        db.query(Alerta)
        .filter(
            Alerta.servidor_id == servidor_id,
            # autoescape: los nombres pueden contener "_" o "%" (comodines de LIKE)
            Alerta.mensaje.startswith(inicio, autoescape=True),
        )
        .order_by(Alerta.tiempo.desc())
        .first()
    )
    if not ultima or ultima.tiempo is None:
        return False
    # El mensaje completo es "<inicio>" o "<inicio> (antes: ...)"
    if ultima.mensaje != inicio and not ultima.mensaje.startswith(inicio + " ("):
        return False
    return ahora_utc() - a_utc(ultima.tiempo) < VENTANA_DEBOUNCE


def _empeora(estado: str, anterior: Optional[str]) -> bool:
    if estado not in ESTADOS_PROBLEMA:
        return False
    return anterior not in ESTADOS_PROBLEMA or (anterior == "degradado" and estado in ESTADOS_GRAVES)


def _parados_desde_el_panel(db: Session, servidor_id, ahora) -> set[Clave]:
    """Servicios cuya última acción completada en los últimos minutos fue "parar"."""
    acciones = (
        db.query(AccionServicio.origen, AccionServicio.nombre, AccionServicio.accion)
        .filter(
            AccionServicio.servidor_id == servidor_id,
            AccionServicio.estado == "completada",
            AccionServicio.terminada >= ahora - VENTANA_PARADA_INTENCIONADA,
        )
        .order_by(AccionServicio.terminada, AccionServicio.id)
    )
    ultima = {clave(origen, nombre): accion for origen, nombre, accion in acciones}
    return {servicio for servicio, accion in ultima.items() if accion == "parar"}


def _foto(servidor: Servidor) -> dict[Clave, dict]:
    return {clave(s.get("origen"), s["nombre"]): s for s in (servidor.servicios_json or [])}


def registrar_informe(
    db: Session, servidor: Servidor, servicios: list[ServicioReportado], origenes: Iterable[str] = ("sistema",)
) -> list[str]:
    """Guarda el informe del agente y devuelve los mensajes de las alertas nuevas."""
    ahora = a_utc_sin_zona(ahora_utc())
    origenes = set(origenes) | {s.origen for s in servicios}
    informados = {clave(s.origen, s.nombre): s for s in servicios}

    # La foto conserva lo de los orígenes que el agente no ha podido leer esta vez
    conservados = [s for s in (servidor.servicios_json or []) if (s.get("origen") or "sistema") not in origenes]
    nuevos = [s.model_dump() for s in servicios]
    servidor.servicios_json = sorted(conservados + nuevos, key=lambda s: ((s.get("origen") or "sistema"), s["nombre"].lower()))
    servidor.servicios_actualizado = ahora

    alertas = []
    parados = _parados_desde_el_panel(db, servidor.id, ahora)
    for vigilado in servidor.servicios_vigilados:
        if vigilado.origen not in origenes:
            continue  # Sin datos de ese origen en este informe: se mantiene el último estado
        informado = informados.get(clave(vigilado.origen, vigilado.nombre))
        if informado:
            estado = informado.estado
            vigilado.descripcion = informado.descripcion
            vigilado.arranque = informado.arranque
            vigilado.detalle = informado.detalle
        elif vigilado.origen == "http":
            # Las comprobaciones las define el panel: si falta, es que el agente aún no la ha recibido
            continue
        else:
            estado = "no_encontrado"

        anterior = vigilado.estado
        if estado != anterior:
            vigilado.cambio_estado = ahora
            intencionado = estado in ("detenido", "fallido") and clave(vigilado.origen, vigilado.nombre) in parados
            if (_empeora(estado, anterior) and not intencionado
                    and not _alerta_reciente(db, servidor.id, vigilado.origen, vigilado.nombre, estado)):
                alertas.append(Alerta(
                    servidor_id=servidor.id,
                    mensaje=mensaje_alerta(vigilado.origen, vigilado.nombre, estado, anterior),
                    leida=False,
                ))
        vigilado.estado = estado
        vigilado.actualizado = ahora

    if alertas:
        db.add_all(alertas)
    db.commit()
    return [alerta.mensaje for alerta in alertas]


def _respuesta_vigilado(vigilado: ServicioVigilado, foto: Optional[dict[Clave, dict]] = None) -> dict:
    foto = _foto(vigilado.servidor) if foto is None else foto
    informado = foto.get(clave(vigilado.origen, vigilado.nombre)) or {}
    return {
        "id": vigilado.id,
        "servidor_id": vigilado.servidor_id,
        "servidor_nombre": vigilado.servidor.nombre,
        "origen": vigilado.origen,
        "nombre": vigilado.nombre,
        "descripcion": vigilado.descripcion,
        "estado": vigilado.estado,
        "arranque": vigilado.arranque,
        "detalle": vigilado.detalle,
        "acciones": informado.get("acciones") or [],
        "actualizado": vigilado.actualizado,
        "cambio_estado": vigilado.cambio_estado,
    }


def servicios_de_servidor(servidor: Servidor) -> dict:
    """Lista completa del último informe (marcando los vigilados) y los vigilados con su estado."""
    vigilados = _ordenar(list(servidor.servicios_vigilados))
    claves_vigiladas = {clave(v.origen, v.nombre) for v in vigilados}
    foto = _foto(servidor)
    disponibles = [
        {**servicio, "origen": servicio.get("origen") or "sistema",
         "vigilado": clave(servicio.get("origen"), servicio["nombre"]) in claves_vigiladas}
        for servicio in (servidor.servicios_json or [])
    ]
    return {
        "actualizado": servidor.servicios_actualizado,
        "disponibles": disponibles,
        "vigilados": [_respuesta_vigilado(v, foto) for v in vigilados],
    }


def _nuevo_vigilado(servidor: Servidor, origen: str, nombre: str) -> ServicioVigilado:
    """Vigilado que toma el estado de la última foto del agente (sin alerta: ya se ve al elegirlo)."""
    servicio = _foto(servidor).get(clave(origen, nombre))
    return ServicioVigilado(
        servidor_id=servidor.id,
        origen=origen,
        nombre=nombre,
        descripcion=servicio.get("descripcion") if servicio else None,
        estado=servicio["estado"] if servicio else None,
        arranque=servicio.get("arranque") if servicio else None,
        detalle=servicio.get("detalle") if servicio else None,
        actualizado=servidor.servicios_actualizado if servicio else None,
    )


def actualizar_vigilados(db: Session, servidor: Servidor, refs: list[ServicioRef]) -> dict:
    """
    Sustituye la lista de servicios vigilados del sistema, Docker y Kubernetes. Los que ya se
    vigilaban conservan su historial de estado. Las comprobaciones HTTP se vigilan siempre: se
    quitan borrando la comprobación.
    """
    pedidas = {clave(r.origen, r.nombre) for r in refs if r.origen != "http"}
    actuales = {clave(v.origen, v.nombre): v for v in servidor.servicios_vigilados}
    for (origen, nombre), vigilado in actuales.items():
        if origen != "http" and (origen, nombre) not in pedidas:
            db.delete(vigilado)

    for origen, nombre in sorted(pedidas - set(actuales)):
        db.add(_nuevo_vigilado(servidor, origen, nombre))
    db.commit()
    db.refresh(servidor)
    return servicios_de_servidor(servidor)


def vigilar(servidor: Servidor, origen: str, nombre: str) -> None:
    """Añade un vigilado si no existe (sin confirmar la transacción)."""
    if not any(v.origen == origen and v.nombre == nombre for v in servidor.servicios_vigilados):
        servidor.servicios_vigilados.append(_nuevo_vigilado(servidor, origen, nombre))


def dejar_de_vigilar(servidor: Servidor, origen: str, nombre: str) -> None:
    """Quita un vigilado (sin confirmar la transacción)."""
    for vigilado in list(servidor.servicios_vigilados):
        if vigilado.origen == origen and vigilado.nombre == nombre:
            servidor.servicios_vigilados.remove(vigilado)


def vigilados_visibles(db: Session, usuario: Usuario, servidor_id=None) -> list[dict]:
    """Servicios vigilados de los servidores que el usuario puede ver, primero los que fallan."""
    servidores = query_servidores_visibles(db, usuario).with_entities(Servidor.id)
    consulta = db.query(ServicioVigilado).filter(ServicioVigilado.servidor_id.in_(servidores))
    if servidor_id is not None:
        consulta = consulta.filter(ServicioVigilado.servidor_id == servidor_id)
    fotos: dict = {}
    respuestas = []
    for vigilado in _ordenar(consulta.all()):
        if vigilado.servidor_id not in fotos:
            fotos[vigilado.servidor_id] = _foto(vigilado.servidor)
        respuestas.append(_respuesta_vigilado(vigilado, fotos[vigilado.servidor_id]))
    return respuestas
