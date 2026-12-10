from datetime import timedelta
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy.orm import Session, aliased

from app.api.deps import get_current_user
from app.api.servidores import get_servidor_permitido
from app.core.tiempo import a_utc, a_utc_sin_zona, ahora_utc
from app.crud import accion as crud_accion
from app.crud import metrica as crud_metrica
from app.crud.servidor import hash_token, ids_servidores_visibles
from app.db.database import get_db
from app.models.models import MetricaHardware, Servidor, Usuario
from app.schemas.metrica import MetricaCreate, MetricaResponse, SerieMetricas
from app.services import lineas_base
from app.services.motor_alertas import evaluar_alertas_bg

router = APIRouter(tags=["Métricas"])

# Las lecturas que el agente reenvía tras una caída del backend no generan alertas
# si son más antiguas que esto: avisarían de un problema que quizá ya pasó.
ANTIGUEDAD_MAXIMA_PARA_ALERTAR = timedelta(minutes=5)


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


def _servidores_consultados(db: Session, usuario: Usuario, servidor_id: Optional[UUID]) -> list:
    """IDs de los servidores a consultar: uno concreto (si el usuario lo ve) o todos los visibles."""
    visibles = ids_servidores_visibles(db, usuario)
    if servidor_id is None:
        return visibles
    if servidor_id not in visibles:
        raise HTTPException(status_code=404, detail="Servidor no encontrado o sin acceso.")
    return [servidor_id]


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
    delega la evaluación de las alertas a una tarea en segundo plano
    para no bloquear la respuesta al agente.
    """
    # Detrás de un proxy (Render) la IP real llega en X-Forwarded-For; uvicorn la aplica
    # gracias a --forwarded-allow-ips (ver docker-entrypoint.sh)
    ip_real = request.client.host if request.client else None
    if ip_real and servidor.ip_direccion != ip_real:
        servidor.ip_direccion = ip_real
        db.commit()

    crud_metrica.create_metrica(db=db, metrica=metrica, servidor_id=servidor.id)

    es_reciente = metrica.tiempo is None or ahora_utc() - a_utc(metrica.tiempo) <= ANTIGUEDAD_MAXIMA_PARA_ALERTAR
    if es_reciente:
        background_tasks.add_task(evaluar_alertas_bg, servidor.id)

    # Las acciones pedidas desde el panel viajan en esta respuesta: el agente no escucha conexiones
    return {"status": "ok", "ordenes": crud_accion.ordenes_para_agente(db, servidor)}


@router.get("/serie", response_model=SerieMetricas)
def obtener_serie_agregada(
    rango: str = Query(crud_metrica.RANGO_POR_DEFECTO, pattern="^(15m|1h|24h|7d)$"),
    servidor_id: Optional[UUID] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user)
):
    """
    Serie temporal para las gráficas del panel: medias por intervalo calculadas en la base
    de datos (10 s para 15 min, 30 s para 1 h, 10 min para 24 h y 1 h para 7 días).
    Sin servidor_id agrega todos los servidores que el usuario puede ver. Con uno concreto,
    cada punto lleva además la banda de lo normal para su hora (umbrales dinámicos).
    """
    ids = _servidores_consultados(db, current_user, servidor_id)
    intervalo, puntos = crud_metrica.serie_agregada(db, ids, rango)
    if servidor_id is not None:
        lineas_base.anadir_bandas(db, db.get(Servidor, servidor_id), puntos)
    return {"rango": rango, "intervalo_segundos": intervalo, "puntos": puntos}


@router.get("/ultimas", response_model=List[MetricaResponse])
def obtener_ultimas_metricas(
    servidor_id: Optional[UUID] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user)
):
    """Última lectura de cada servidor visible (o de uno concreto)."""
    ids = _servidores_consultados(db, current_user, servidor_id)
    return crud_metrica.ultimas_por_servidor(db, ids)


@router.get("/", response_model=List[MetricaResponse])
def obtener_metricas_globales(
    rango: str = Query(crud_metrica.RANGO_POR_DEFECTO, pattern="^(15m|1h|24h|7d)$"),
    servidor_id: Optional[UUID] = None,
    limit: int = Query(1000, ge=1, le=5000),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user)
):
    """
    Lecturas sin agregar dentro de un rango temporal (como mucho `limit`, las más recientes).
    Para dibujar gráficas usa /serie, que devuelve los datos ya agregados.
    """
    ids = _servidores_consultados(db, current_user, servidor_id)
    if not ids:
        return []

    duracion, _ = crud_metrica.RANGOS[rango]
    desde = a_utc_sin_zona(ahora_utc() - duracion)

    recientes = (
        db.query(MetricaHardware)
        .filter(MetricaHardware.servidor_id.in_(ids), MetricaHardware.tiempo >= desde)
        .order_by(MetricaHardware.tiempo.desc())
        .limit(limit)
        .all()
    )
    return list(reversed(recientes))


@router.get("/{servidor_id}", response_model=List[MetricaResponse])
def obtener_historial_metricas(
    limit: int = Query(50, ge=1, le=1000),
    db: Session = Depends(get_db),
    servidor: Servidor = Depends(get_servidor_permitido)
):
    """
    Recupera las últimas N métricas de un servidor, ordenadas cronológicamente.
    get_servidor_permitido garantiza que el usuario puede ver el servidor.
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

    return db.query(MetricaAlias).order_by(MetricaAlias.tiempo.asc()).all()
