from typing import Optional
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.metricas import verificar_token_servidor
from app.crud import servicio as crud_servicio
from app.crud.servidor import ids_servidores_visibles
from app.db.database import get_db
from app.models.models import Servidor, Usuario
from app.schemas.servicio import ComprobacionAgente, InformeServicios, ServicioVigiladoResponse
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
    mensajes = crud_servicio.registrar_informe(db, servidor, informe.servicios, informe.origenes)
    if mensajes:
        background_tasks.add_task(notificar_alertas_servicios_bg, servidor.id, mensajes)
    comprobaciones = [ComprobacionAgente.model_validate(c).model_dump() for c in servidor.comprobaciones_http]
    return {"status": "ok", "alertas": len(mensajes), "comprobaciones": comprobaciones}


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
