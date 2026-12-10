from typing import Optional
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.metricas import verificar_token_servidor
from app.crud import accion as crud_accion
from app.crud import servicio as crud_servicio
from app.crud.servidor import ids_servidores_visibles
from app.db.database import get_db
from app.models.models import Servidor, Usuario
from app.schemas.servicio import AccionResponse, ComprobacionAgente, InformeServicios, ResultadoAccion, ServicioVigiladoResponse
from app.services.alertas_servicios import notificar_alertas_servicios_bg

router = APIRouter(tags=["Servicios"])


@router.post("/")
def registrar_servicios(
    informe: InformeServicios,
    background_tasks: BackgroundTasks,
    servidor: Servidor = Depends(verificar_token_servidor),
    db: Session = Depends(get_db),
):
    """
    Recibe del agente la lista completa de servicios (cada minuto), guarda la foto más reciente
    y actualiza los servicios vigilados, alertando de los que fallan. En la respuesta van las
    comprobaciones HTTP que el agente debe ejecutar hasta el próximo informe.
    """
    eventos = crud_servicio.registrar_informe(db, servidor, informe.servicios, informe.origenes)
    if eventos:
        background_tasks.add_task(notificar_alertas_servicios_bg, servidor.id, eventos)
    comprobaciones = [ComprobacionAgente.model_validate(c).model_dump() for c in servidor.comprobaciones_http]
    nuevas = sum(1 for evento in eventos if evento.tipo == "nueva")
    return {"status": "ok", "alertas": nuevas, "comprobaciones": comprobaciones}


@router.get("/vigilados", response_model=list[ServicioVigiladoResponse])
def listar_vigilados(
    servidor_id: Optional[UUID] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    """Servicios vigilados de los servidores visibles (o de uno), primero los que fallan."""
    if servidor_id is not None and servidor_id not in ids_servidores_visibles(db, current_user):
        raise HTTPException(status_code=404, detail="Servidor no encontrado.")
    return crud_servicio.vigilados_visibles(db, current_user, servidor_id)


@router.get("/acciones", response_model=list[AccionResponse])
def listar_acciones(
    servidor_id: Optional[UUID] = None,
    limite: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    """Historial de acciones (reiniciar, parar, arrancar) de los servidores visibles, o de uno."""
    if servidor_id is not None and servidor_id not in ids_servidores_visibles(db, current_user):
        raise HTTPException(status_code=404, detail="Servidor no encontrado.")
    return crud_accion.listar(db, current_user, servidor_id, limite)


@router.post("/acciones/{accion_id}/resultado", response_model=AccionResponse)
def registrar_resultado_accion(
    accion_id: int,
    datos: ResultadoAccion,
    servidor: Servidor = Depends(verificar_token_servidor),
    db: Session = Depends(get_db),
):
    """El agente informa de cómo ha ido una acción. Solo se acepta del agente del propio servidor."""
    return crud_accion.respuesta(crud_accion.registrar_resultado(db, servidor, accion_id, datos))
