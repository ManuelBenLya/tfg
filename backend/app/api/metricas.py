from fastapi import APIRouter, Depends, HTTPException, Header, Query, status, Request, BackgroundTasks
from sqlalchemy.orm import Session, aliased
from typing import List, Optional
from datetime import datetime, timedelta, timezone
import uuid

from app.db.database import get_db
from app.schemas.metrica import MetricaCreate, MetricaResponse
from app.crud import metrica as crud_metrica
from app.crud.servidor import hash_token
from app.models.models import Servidor, MetricaHardware, Usuario
from app.api.deps import get_current_user
from app.api.servidores import get_servidor_permitido
from app.models.enums import RolUsuario
from app.services.motor_alertas import evaluar_umbrales_y_alertar_bg

router = APIRouter(tags=["Métricas"])

def verificar_token_servidor(
    x_server_token: str = Header(..., description="Token de autenticación del servidor"),
    db: Session = Depends(get_db)
):
    """
    Dependencia que autentica al agente recolector comparando el hash SHA-256
    del token enviado con el almacenado en la base de datos.
    """
    token_hash = hash_token(x_server_token)
    servidor = db.query(Servidor).filter(Servidor.token_auth == token_hash).first()
    
    if not servidor:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de servidor inválido o máquina no registrada"
        )
    
    return servidor


@router.post("/", status_code=status.HTTP_201_CREATED)
def registrar_metrica(
    metrica: MetricaCreate,
    request: Request,
    background_tasks: BackgroundTasks,
    servidor: Servidor = Depends(verificar_token_servidor), 
    db: Session = Depends(get_db)
):
    """
    Recibe una lectura de hardware desde el agente, la persiste y
    delega la evaluación de umbrales a un hilo en segundo plano
    para no bloquear la respuesta al agente.
    """
    ip_real = request.client.host

    if servidor.ip_direccion != ip_real:
        servidor.ip_direccion = ip_real 
        db.commit()

    crud_metrica.create_metrica(db=db, metrica=metrica, servidor_id=servidor.id)
    
    background_tasks.add_task(evaluar_umbrales_y_alertar_bg, metrica.model_dump(), servidor.id)
    
    return {"status": "ok"}


@router.get("/{servidor_id}", response_model=List[MetricaResponse])
def obtener_historial_metricas(
    limit: int = Query(50, ge=1, le=1000),
    db: Session = Depends(get_db),
    servidor: Servidor = Depends(get_servidor_permitido)
):
    """
    Recupera las últimas N métricas de un servidor, ordenadas cronológicamente.
    get_servidor_permitido garantiza que el servidor pertenece a la empresa del
    usuario y que este tiene acceso asignado (antes cualquier usuario autenticado
    de cualquier empresa podía leerlas conociendo el UUID).
    """
    # Subquery para obtener las últimas N métricas DESC y luego reordenarlas ASC,
    # ya que necesitamos las más recientes pero en orden cronológico para las gráficas
    subquery = (
        db.query(MetricaHardware)
        .filter(MetricaHardware.servidor_id == servidor.id)
        .order_by(MetricaHardware.tiempo.desc())
        .limit(limit)
        .subquery()
    )

    MetricaAlias = aliased(MetricaHardware, subquery)

    metricas = db.query(MetricaAlias).order_by(MetricaAlias.tiempo.asc()).all()
    return metricas


@router.get("/", response_model=List[MetricaResponse])
def obtener_metricas_globales(
    rango: Optional[str] = '1h', 
    servidor_id: Optional[str] = None, 
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user)
):
    """
    Devuelve métricas filtradas por rango temporal, respetando
    el control de acceso basado en roles (RBAC) del modelo multi-tenant.
    """
    ahora = datetime.now(timezone.utc)
    
    if rango == '15m': fecha_limite = ahora - timedelta(minutes=15)
    elif rango == '1h': fecha_limite = ahora - timedelta(hours=1)
    elif rango == '24h': fecha_limite = ahora - timedelta(hours=24)
    elif rango == '7d': fecha_limite = ahora - timedelta(days=7)
    else: fecha_limite = ahora - timedelta(hours=1)

    # RBAC: admins ven todos los servidores de su empresa;
    # técnicos solo ven los que tienen asignados en la tabla intermedia
    if current_user.rol == RolUsuario.ADMIN:
        servidores_bd = db.query(Servidor.id).filter(Servidor.empresa_id == current_user.empresa_id).all()
        servidores_permitidos = {s.id for s in servidores_bd}
    else:
        servidores_permitidos = {s.id for s in current_user.servidores_supervisados}

    if not servidores_permitidos:
        return []

    query = db.query(MetricaHardware).filter(
        MetricaHardware.tiempo >= fecha_limite,
        MetricaHardware.servidor_id.in_(list(servidores_permitidos))
    )

    if servidor_id:
        try:
            sid = uuid.UUID(servidor_id)
            if sid not in servidores_permitidos and str(sid) not in servidores_permitidos:
                raise HTTPException(status_code=403, detail="Acceso denegado a este servidor.")
        except ValueError:
            raise HTTPException(status_code=400, detail="ID de servidor inválido.")
        query = query.filter(MetricaHardware.servidor_id == sid)

    metricas = query.order_by(MetricaHardware.tiempo.asc()).all()
    return metricas