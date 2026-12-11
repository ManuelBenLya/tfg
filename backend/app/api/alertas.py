from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import case
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, ip_cliente
from app.crud import alerta as crud_alerta
from app.crud.servidor import ids_servidores_visibles
from app.db.database import get_db
from app.models.models import Alerta, Servidor, Usuario
from app.schemas.alerta import AlertaResponse
from app.services import auditoria
from app.services.auditoria import Objetivo, describir_alerta

router = APIRouter(tags=["Alertas"])


def _respuesta(alerta: Alerta, servidor_nombre: str) -> dict:
    return {
        "id": alerta.id,
        "servidor_id": alerta.servidor_id,
        "servidor_nombre": servidor_nombre,
        "clave": alerta.clave,
        "tipo": alerta.tipo,
        "gravedad": alerta.gravedad,
        "estado": alerta.estado,
        "mensaje": alerta.mensaje,
        "valor": alerta.valor,
        "limite": alerta.limite,
        "tiempo": alerta.tiempo,
        "ultima_vez": alerta.ultima_vez,
        "resuelta_en": alerta.resuelta_en,
        "resolucion": alerta.resolucion,
        "reconocida_por": alerta.reconocida_por_email,
        "reconocida_en": alerta.reconocida_en,
        "silenciada": bool(alerta.silenciada),
    }


def _listar(db: Session, usuario: Usuario, estado: str, limite: int) -> list[dict]:
    """
    Alertas de los servidores que el usuario puede ver (todos los de su empresa si es
    administrador; los asignados si es técnico), con el nombre del servidor incluido.
    Las activas salen primero las críticas; el resto, las más recientes primero.
    """
    ids = ids_servidores_visibles(db, usuario)
    if not ids:
        return []

    consulta = (
        db.query(Alerta, Servidor.nombre)
        .join(Servidor, Servidor.id == Alerta.servidor_id)
        .filter(Alerta.servidor_id.in_(ids))
    )
    if estado in ("activas", "pendientes"):
        consulta = consulta.filter(Alerta.estado == "activa").order_by(case((Alerta.gravedad == "critico", 0), else_=1))
    elif estado == "resueltas":
        consulta = consulta.filter(Alerta.estado == "resuelta")

    filas = consulta.order_by(Alerta.tiempo.desc(), Alerta.id.desc()).limit(limite).all()
    return [_respuesta(alerta, nombre) for alerta, nombre in filas]


@router.get("/", response_model=List[AlertaResponse])
def listar_alertas(
    # "pendientes" se mantiene como sinónimo de "activas" (nombre anterior)
    estado: str = Query("todas", pattern="^(todas|activas|pendientes|resueltas)$"),
    limite: int = Query(200, ge=1, le=1000),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user)
):
    """Historial de alertas, filtrable por estado."""
    return _listar(db, current_user, estado, limite)


@router.get("/pendientes", response_model=List[AlertaResponse])
def obtener_alertas_activas(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user)
):
    """Alertas activas de los servidores visibles para el usuario (barra lateral y panel)."""
    return _listar(db, current_user, "activas", 1000)


def _alerta_visible(db: Session, alerta_id: int, usuario: Usuario) -> tuple[Alerta, str]:
    """
    La alerta, si el usuario puede ver el servidor que la generó (misma empresa y, si es
    técnico, servidor asignado).
    """
    fila = (
        db.query(Alerta, Servidor.nombre)
        .join(Servidor, Servidor.id == Alerta.servidor_id)
        .filter(Alerta.id == alerta_id)
        .first()
    )
    if not fila:
        raise HTTPException(status_code=404, detail="Alerta no encontrada")
    if fila[0].servidor_id not in ids_servidores_visibles(db, usuario):
        raise HTTPException(status_code=403, detail="No tienes permisos sobre esta alerta")
    return fila


@router.patch("/{alerta_id}/reconocer", response_model=AlertaResponse)
def reconocer_alerta(
    alerta_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    ip: Optional[str] = Depends(ip_cliente),
):
    """'Lo estoy mirando': queda constancia de quién la ha visto. La alerta sigue activa."""
    alerta, nombre = _alerta_visible(db, alerta_id, current_user)
    if alerta.estado != "activa":
        raise HTTPException(status_code=409, detail="La alerta ya está resuelta")
    if alerta.reconocida_en is None:
        auditoria.registrar(db, "alerta.reconocer", usuario=current_user, ip=ip, detalle=describir_alerta(alerta),
                            objetivo=Objetivo("servidor", str(alerta.servidor_id), nombre))
    crud_alerta.reconocer(alerta, current_user)
    db.commit()
    return _respuesta(alerta, nombre)


@router.patch("/{alerta_id}/resolver", response_model=AlertaResponse)
def resolver_alerta(
    alerta_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    ip: Optional[str] = Depends(ip_cliente),
):
    """
    Da la alerta por resuelta a mano. Si el problema sigue, se vuelve a abrir cuando se cumpla
    de nuevo durante toda la ventana de duración (o, en los servicios, con el siguiente fallo).
    """
    alerta, nombre = _alerta_visible(db, alerta_id, current_user)
    if alerta.estado == "activa":
        # Si nadie la había reconocido, queda constancia de quién la cerró
        crud_alerta.reconocer(alerta, current_user)
        crud_alerta.resolver(alerta, texto=alerta.mensaje, resolucion="manual")
        auditoria.registrar(db, "alerta.resolver", usuario=current_user, ip=ip, detalle=describir_alerta(alerta),
                            objetivo=Objetivo("servidor", str(alerta.servidor_id), nombre))
        db.commit()
    return _respuesta(alerta, nombre)


@router.patch("/{alerta_id}/marcar-leida", response_model=AlertaResponse)
def marcar_alerta_leida(
    alerta_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    ip: Optional[str] = Depends(ip_cliente),
):
    """Nombre anterior de /resolver: se mantiene por compatibilidad."""
    return resolver_alerta(alerta_id, db, current_user, ip)
