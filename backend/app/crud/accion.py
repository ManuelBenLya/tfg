"""
Acciones remotas sobre servicios vigilados: reiniciar, parar y arrancar.

Flujo: un administrador pide la acción (pendiente) -> el agente la recoge en la respuesta a su
siguiente envío de métricas, cada 5 s (enviada) -> la ejecuta y devuelve el resultado
(completada o fallida). Si el agente no la recoge o no responde a tiempo, caduca.

Medidas de seguridad en el backend (el agente aplica las suyas):
  * solo administradores, solo servicios vigilados y solo acciones que el agente anuncia en su
    último informe (desactivadas por defecto en el agente);
  * una acción en curso por servicio y un máximo por servidor;
  * cada orden se entrega una sola vez y solo al agente de su servidor.
"""
from datetime import timedelta
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.tiempo import a_utc_sin_zona, ahora_utc
from app.crud.servicio import clave
from app.crud.servidor import query_servidores_visibles
from app.models.models import AccionServicio, ServicioVigilado, Servidor, Usuario
from app.schemas.servicio import AccionCrear, ResultadoAccion

EN_CURSO = ("pendiente", "enviada")
MAX_EN_CURSO_POR_SERVIDOR = 5
# El agente pregunta cada 5 s: si en 2 minutos no la ha recogido, es que no está conectado
CADUCIDAD_PENDIENTE = timedelta(minutes=2)
# Parar un servicio puede tardar (systemd espera hasta 90 s por defecto), pero no tanto
CADUCIDAD_ENVIADA = timedelta(minutes=10)

MOTIVO_CADUCADA_PENDIENTE = "El agente no la recogió a tiempo (¿está desconectado?)."
MOTIVO_CADUCADA_ENVIADA = "El agente no informó del resultado."


def _ahora():
    return a_utc_sin_zona(ahora_utc())


def respuesta(accion: AccionServicio) -> dict:
    return {
        "id": accion.id,
        "servidor_id": accion.servidor_id,
        "servidor_nombre": accion.servidor.nombre,
        "origen": accion.origen,
        "nombre": accion.nombre,
        "accion": accion.accion,
        "estado": accion.estado,
        "resultado": accion.resultado,
        "usuario_email": accion.usuario_email,
        "creada": accion.creada,
        "enviada": accion.enviada,
        "terminada": accion.terminada,
    }


def caducar(db: Session, servidor_ids: Optional[list] = None) -> None:
    """Marca como caducadas las acciones que llevan demasiado tiempo sin avanzar."""
    ahora = _ahora()
    consulta = db.query(AccionServicio).filter(AccionServicio.estado.in_(EN_CURSO))
    if servidor_ids is not None:
        consulta = consulta.filter(AccionServicio.servidor_id.in_(servidor_ids))
    cambios = False
    for accion in consulta.all():
        if accion.estado == "pendiente" and ahora - accion.creada > CADUCIDAD_PENDIENTE:
            accion.estado, accion.resultado = "caducada", MOTIVO_CADUCADA_PENDIENTE
        elif accion.estado == "enviada" and accion.enviada and ahora - accion.enviada > CADUCIDAD_ENVIADA:
            accion.estado, accion.resultado = "caducada", MOTIVO_CADUCADA_ENVIADA
        else:
            continue
        accion.terminada = ahora
        cambios = True
    if cambios:
        db.commit()


def crear(db: Session, servidor: Servidor, usuario: Usuario, datos: AccionCrear) -> AccionServicio:
    vigilado = (
        db.query(ServicioVigilado)
        .filter_by(servidor_id=servidor.id, origen=datos.origen, nombre=datos.nombre)
        .first()
    )
    if not vigilado:
        raise HTTPException(status_code=400, detail="Solo se puede actuar sobre servicios vigilados.")

    foto = {clave(s.get("origen"), s["nombre"]): s for s in (servidor.servicios_json or [])}
    anunciadas = (foto.get(clave(datos.origen, datos.nombre)) or {}).get("acciones") or []
    if datos.accion not in anunciadas:
        raise HTTPException(
            status_code=400,
            detail="El agente de este servidor no permite esa acción sobre este servicio: activa «Permitir "
                   "acciones desde el panel» en su menú (o arráncalo con --permitir-acciones) y comprueba que "
                   "tiene permisos suficientes.",
        )

    caducar(db, [servidor.id])
    en_curso = db.query(AccionServicio).filter(
        AccionServicio.servidor_id == servidor.id, AccionServicio.estado.in_(EN_CURSO)
    ).all()
    if any(a.origen == datos.origen and a.nombre == datos.nombre for a in en_curso):
        raise HTTPException(status_code=409, detail="Ya hay una acción en curso sobre este servicio.")
    if len(en_curso) >= MAX_EN_CURSO_POR_SERVIDOR:
        raise HTTPException(status_code=429, detail="Hay demasiadas acciones en curso en este servidor: espera a que terminen.")

    accion = AccionServicio(
        servidor_id=servidor.id,
        usuario_id=usuario.id,
        usuario_email=usuario.email,
        origen=datos.origen,
        nombre=datos.nombre,
        accion=datos.accion,
        estado="pendiente",
        creada=_ahora(),
    )
    db.add(accion)
    db.commit()
    db.refresh(accion)
    return accion


def ordenes_para_agente(db: Session, servidor: Servidor) -> list[dict]:
    """Acciones pendientes del servidor, que se marcan como enviadas: cada una se entrega una vez."""
    pendientes = (
        db.query(AccionServicio)
        .filter(AccionServicio.servidor_id == servidor.id, AccionServicio.estado == "pendiente")
        .order_by(AccionServicio.id)
        .all()
    )
    if not pendientes:
        return []
    ahora = _ahora()
    ordenes = []
    for accion in pendientes:
        if ahora - accion.creada > CADUCIDAD_PENDIENTE:
            accion.estado, accion.resultado, accion.terminada = "caducada", MOTIVO_CADUCADA_PENDIENTE, ahora
            continue
        accion.estado, accion.enviada = "enviada", ahora
        ordenes.append({"id": accion.id, "origen": accion.origen, "nombre": accion.nombre, "accion": accion.accion})
    db.commit()
    return ordenes


def registrar_resultado(db: Session, servidor: Servidor, accion_id: int, datos: ResultadoAccion) -> AccionServicio:
    accion = db.query(AccionServicio).filter_by(id=accion_id, servidor_id=servidor.id).first()
    if not accion:
        raise HTTPException(status_code=404, detail="Acción no encontrada.")
    if accion.estado != "enviada":
        raise HTTPException(status_code=409, detail=f"La acción ya no admite resultado (estado: {accion.estado}).")
    accion.estado = datos.estado
    accion.resultado = datos.resultado
    accion.terminada = _ahora()
    db.commit()
    db.refresh(accion)
    return accion


def listar(db: Session, usuario: Usuario, servidor_id=None, limite: int = 100) -> list[dict]:
    """Historial de acciones de los servidores que el usuario puede ver, de la más reciente a la más antigua."""
    visibles = [fila.id for fila in query_servidores_visibles(db, usuario).with_entities(Servidor.id).all()]
    if servidor_id is not None:
        visibles = [s for s in visibles if s == servidor_id]
    if not visibles:
        return []
    caducar(db, visibles)
    acciones = (
        db.query(AccionServicio)
        .filter(AccionServicio.servidor_id.in_(visibles))
        .order_by(AccionServicio.creada.desc(), AccionServicio.id.desc())
        .limit(limite)
        .all()
    )
    return [respuesta(a) for a in acciones]

