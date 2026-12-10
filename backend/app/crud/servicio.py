"""
Servicios de un servidor: del sistema (systemd o Windows), contenedores de Docker, workloads de
Kubernetes y comprobaciones HTTP. Cada uno se identifica por su origen y su nombre.

El agente envía cada minuto la lista completa. De esa lista se guarda solo la foto más reciente
(para poder elegir qué vigilar) y se actualiza el estado de los servicios vigilados. Cuando uno
vigilado PASA a un estado con problemas se abre su alerta (degradado es aviso; caído, crítico);
si empeora, sube a crítico, y se resuelve sola cuando lleva un par de minutos activo.
"""
from datetime import timedelta
from typing import Iterable, Optional

from sqlalchemy.orm import Session

from app.core.tiempo import a_utc_sin_zona, ahora_utc
from app.crud import alerta as crud_alerta
from app.crud.alerta import EventoAlerta
from app.crud.servidor import query_servidores_visibles
from app.models.models import AccionServicio, ServicioVigilado, Servidor, Usuario
from app.schemas.servicio import ServicioRef, ServicioReportado

ESTADOS_PROBLEMA = {"fallido", "degradado", "detenido", "no_encontrado"}
# Dentro de los problemas, "degradado" es el leve: pasar de degradado a caído también avisa
ESTADOS_GRAVES = ESTADOS_PROBLEMA - {"degradado"}
ESTADOS_TRANSICION = {"iniciando", "deteniendo", "recargando", "pausado"}

# La alerta se resuelve cuando el servicio lleva este tiempo activo: si se reinicia en bucle,
# sigue siendo la misma alerta en lugar de abrirse y cerrarse cada minuto
ACTIVO_PARA_RESOLVER = timedelta(minutes=2)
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


def clave_alerta(origen: str, nombre: str) -> str:
    return f"servicio:{origen}:{nombre}"


def gravedad_alerta(estado: str) -> str:
    return "aviso" if estado == "degradado" else "critico"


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
) -> list[EventoAlerta]:
    """Guarda el informe del agente y devuelve los cambios de sus alertas que hay que notificar."""
    momento = ahora_utc()
    ahora = a_utc_sin_zona(momento)
    origenes = set(origenes) | {s.origen for s in servicios}
    informados = {clave(s.origen, s.nombre): s for s in servicios}

    # La foto conserva lo de los orígenes que el agente no ha podido leer esta vez
    conservados = [s for s in (servidor.servicios_json or []) if (s.get("origen") or "sistema") not in origenes]
    nuevos = [s.model_dump() for s in servicios]
    servidor.servicios_json = sorted(conservados + nuevos, key=lambda s: ((s.get("origen") or "sistema"), s["nombre"].lower()))
    servidor.servicios_actualizado = ahora

    eventos = []
    activas = crud_alerta.activas(db, servidor.id, prefijo="servicio:")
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
        clave_de_alerta = clave_alerta(vigilado.origen, vigilado.nombre)
        alerta = activas.get(clave_de_alerta)
        if estado != anterior:
            vigilado.cambio_estado = ahora
            intencionado = estado in ("detenido", "fallido") and clave(vigilado.origen, vigilado.nombre) in parados
            if _empeora(estado, anterior) and not intencionado:
                gravedad = gravedad_alerta(estado)
                mensaje = mensaje_alerta(vigilado.origen, vigilado.nombre, estado, anterior)
                if alerta is None:
                    alerta, evento = crud_alerta.abrir(
                        db, servidor, clave=clave_de_alerta, tipo="servicio", gravedad=gravedad,
                        mensaje=mensaje, ahora=momento,
                    )
                    activas[clave_de_alerta] = alerta
                    eventos.append(evento)
                elif crud_alerta.sube(alerta.gravedad, gravedad):
                    eventos.append(crud_alerta.escalar(alerta, gravedad=gravedad, mensaje=mensaje, ahora=momento))
        vigilado.estado = estado
        vigilado.actualizado = ahora

        if alerta is not None:
            if estado in ESTADOS_PROBLEMA:
                alerta.ultima_vez = momento
            elif estado == "activo" and vigilado.cambio_estado and ahora - vigilado.cambio_estado >= ACTIVO_PARA_RESOLVER:
                texto = f"{PREFIJO_ALERTA} {etiqueta(vigilado.origen, vigilado.nombre)} vuelve a estar activo"
                eventos.append(crud_alerta.resolver(alerta, texto=texto, ahora=momento))

    db.commit()
    return eventos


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
            _resolver_sin_vigilancia(db, servidor, origen, nombre)

    for origen, nombre in sorted(pedidas - set(actuales)):
        db.add(_nuevo_vigilado(servidor, origen, nombre))
    db.commit()
    db.refresh(servidor)
    return servicios_de_servidor(servidor)


def _resolver_sin_vigilancia(db: Session, servidor: Servidor, origen: str, nombre: str) -> None:
    """Si ya no se vigila, su alerta activa (si la hay) deja de tener sentido."""
    alerta = crud_alerta.activas(db, servidor.id).get(clave_alerta(origen, nombre))
    if alerta is not None:
        crud_alerta.resolver(alerta, texto=alerta.mensaje, resolucion="sin_vigilancia")


def vigilar(servidor: Servidor, origen: str, nombre: str) -> None:
    """Añade un vigilado si no existe (sin confirmar la transacción)."""
    if not any(v.origen == origen and v.nombre == nombre for v in servidor.servicios_vigilados):
        servidor.servicios_vigilados.append(_nuevo_vigilado(servidor, origen, nombre))


def dejar_de_vigilar(db: Session, servidor: Servidor, origen: str, nombre: str) -> None:
    """Quita un vigilado y resuelve su alerta activa (sin confirmar la transacción)."""
    for vigilado in list(servidor.servicios_vigilados):
        if vigilado.origen == origen and vigilado.nombre == nombre:
            servidor.servicios_vigilados.remove(vigilado)
    _resolver_sin_vigilancia(db, servidor, origen, nombre)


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
