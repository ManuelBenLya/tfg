from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.crud.servidor import ids_servidores_visibles
from app.db.database import get_db
from app.models.models import Alerta, Servidor, Usuario
from app.schemas.alerta import AlertaResponse

router = APIRouter(tags=["Alertas"])


def _listar(db: Session, usuario: Usuario, estado: str, limite: int) -> list[dict]:
    """
    Alertas de los servidores que el usuario puede ver (todos los de su empresa si es
    administrador; los asignados si es técnico), con el nombre del servidor incluido.
    """
    ids = ids_servidores_visibles(db, usuario)
    if not ids:
        return []

    consulta = (
        db.query(Alerta, Servidor.nombre)
        .join(Servidor, Servidor.id == Alerta.servidor_id)
        .filter(Alerta.servidor_id.in_(ids))
    )
    if estado == "pendientes":
        consulta = consulta.filter(Alerta.leida.is_(False))
    elif estado == "resueltas":
        consulta = consulta.filter(Alerta.leida.is_(True))

    filas = consulta.order_by(Alerta.tiempo.desc(), Alerta.id.desc()).limit(limite).all()
    return [
        {
            "id": alerta.id,
            "servidor_id": alerta.servidor_id,
            "servidor_nombre": nombre,
            "mensaje": alerta.mensaje,
            "leida": bool(alerta.leida),
            "tiempo": alerta.tiempo,
        }
        for alerta, nombre in filas
    ]


@router.get("/", response_model=List[AlertaResponse])
def listar_alertas(
    estado: str = Query("todas", pattern="^(todas|pendientes|resueltas)$"),
    limite: int = Query(200, ge=1, le=1000),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user)
):
    """Historial de alertas (las más recientes primero), filtrable por estado."""
    return _listar(db, current_user, estado, limite)


@router.get("/pendientes", response_model=List[AlertaResponse])
def obtener_alertas_pendientes(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user)
):
    """Alertas sin resolver de los servidores visibles para el usuario."""
    return _listar(db, current_user, "pendientes", 1000)


@router.patch("/{alerta_id}/marcar-leida")
def marcar_alerta_leida(
    alerta_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user)
):
    """
    Marca una alerta como resuelta tras verificar que el usuario puede ver el
    servidor que la generó (misma empresa y, si es técnico, servidor asignado).
    """
    alerta = db.query(Alerta).filter(Alerta.id == alerta_id).first()
    if not alerta:
        raise HTTPException(status_code=404, detail="Alerta no encontrada")

    if alerta.servidor_id not in ids_servidores_visibles(db, current_user):
        raise HTTPException(status_code=403, detail="No tienes permisos sobre esta alerta")

    alerta.leida = True
    db.commit()

    return {"mensaje": "Alerta marcada como leída correctamente", "id": alerta_id}
