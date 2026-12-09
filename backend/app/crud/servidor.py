from datetime import timedelta
import hashlib
import secrets

from sqlalchemy import func, text
from sqlalchemy.orm import Query, Session

from app.core.config import settings
from app.core.tiempo import ahora_utc, a_utc
from app.models.enums import RolUsuario
from app.models.models import MetricaHardware, Servidor, Usuario
from app.schemas.servidor import ServidorCreate


def hash_token(token: str) -> str:
    """Hash SHA-256 del token del agente (suficiente para tokens aleatorios de alta entropía)."""
    return hashlib.sha256(token.encode()).hexdigest()


def _nuevo_token() -> tuple[str, str]:
    """Genera un token aleatorio y devuelve (token_en_claro, hash)."""
    token_plano = secrets.token_urlsafe(32)
    return token_plano, hash_token(token_plano)


# -------------------------------------------------------------------
# CONTROL DE ACCESO
# -------------------------------------------------------------------
def query_servidores_visibles(db: Session, usuario: Usuario) -> Query:
    """
    Única regla de visibilidad de servidores para toda la API:
      - un administrador ve TODOS los servidores de su empresa (aunque los creara otro admin);
      - un usuario técnico solo ve los que tiene asignados en la tabla usuario_servidor.
    Antes cada endpoint aplicaba su propia regla y un segundo administrador no veía en el
    listado los servidores creados por el primero, aunque sí recibía sus alertas.
    """
    consulta = db.query(Servidor).filter(Servidor.empresa_id == usuario.empresa_id)
    if usuario.rol != RolUsuario.ADMIN:
        consulta = consulta.filter(Servidor.usuarios_con_acceso.any(Usuario.id == usuario.id))
    return consulta


def ids_servidores_visibles(db: Session, usuario: Usuario) -> list:
    return [fila.id for fila in query_servidores_visibles(db, usuario).with_entities(Servidor.id)]


# -------------------------------------------------------------------
# ALTA Y TOKENS
# -------------------------------------------------------------------
def create_servidor(db: Session, servidor: ServidorCreate, empresa_id, admin: Usuario) -> tuple[Servidor, str]:
    """
    Crea un servidor con un token de autenticación aleatorio.
    En BD solo se persiste el hash SHA-256; se devuelve el servidor y el token
    en claro por separado para que el llamante lo muestre una única vez.
    """
    token_plano, token_hash = _nuevo_token()

    db_servidor = Servidor(
        nombre=servidor.nombre,
        ip_direccion=servidor.ip_direccion,
        estado="Offline",
        token_auth=token_hash,
        empresa_id=empresa_id,
    )

    # El admin que registra el servidor queda asignado (sirve para las notificaciones)
    db_servidor.usuarios_con_acceso.append(admin)

    db.add(db_servidor)
    db.commit()
    db.refresh(db_servidor)

    return db_servidor, token_plano


def regenerar_token(db: Session, servidor: Servidor) -> str:
    """Sustituye el token del agente por uno nuevo; el anterior deja de funcionar al instante."""
    token_plano, token_hash = _nuevo_token()
    servidor.token_auth = token_hash
    db.commit()
    return token_plano


# -------------------------------------------------------------------
# ESTADO ONLINE / OFFLINE
# -------------------------------------------------------------------
def calcular_estados(db: Session, servidores: list[Servidor]) -> list[Servidor]:
    """
    Asigna a cada servidor su estado Online/Offline según la última métrica recibida.
    Una sola consulta agrupada para todos los servidores (evita el problema N+1).
    """
    if not servidores:
        return servidores

    ultimos = (
        db.query(MetricaHardware.servidor_id, func.max(MetricaHardware.tiempo).label("ultimo"))
        .filter(MetricaHardware.servidor_id.in_([s.id for s in servidores]))
        .group_by(MetricaHardware.servidor_id)
        .all()
    )
    mapa = {fila.servidor_id: fila.ultimo for fila in ultimos}
    limite = ahora_utc() - timedelta(seconds=settings.SEGUNDOS_PARA_OFFLINE)

    for servidor in servidores:
        ultimo = mapa.get(servidor.id)
        servidor.estado = "Online" if ultimo is not None and a_utc(ultimo) >= limite else "Offline"
    return servidores


# -------------------------------------------------------------------
# INFORME PDF
# -------------------------------------------------------------------
def obtener_promedio_metricas_24h(db: Session, servidor_id):
    """
    Medias de las últimas 24 horas para el informe PDF.
    En PostgreSQL se lee la vista `metricas_promedio_1h` (continuous aggregate de TimescaleDB
    con agregación en tiempo real, o vista normal si TimescaleDB no está disponible).
    En otros motores (SQLite en los tests) se calcula directamente sobre la tabla.
    """
    if db.get_bind().dialect.name == "postgresql":
        consulta = text("""
            SELECT
                AVG(cpu_avg)     AS cpu_avg,
                AVG(ram_avg)     AS ram_avg,
                AVG(ram_pct_avg) AS ram_pct_avg,
                AVG(disco_avg)   AS disco_avg,
                AVG(red_avg)     AS red_avg
            FROM metricas_promedio_1h
            WHERE servidor_id = :servidor_id
              AND bucket >= (NOW() AT TIME ZONE 'UTC') - INTERVAL '24 hours'
        """)
        return db.execute(consulta, {"servidor_id": str(servidor_id)}).fetchone()

    desde = (ahora_utc() - timedelta(hours=24)).replace(tzinfo=None)
    return (
        db.query(
            func.avg(MetricaHardware.cpu_usage_pct).label("cpu_avg"),
            func.avg(MetricaHardware.ram_usage_mb).label("ram_avg"),
            func.avg(MetricaHardware.ram_usage_mb * 100.0 / func.nullif(MetricaHardware.ram_total_mb, 0)).label("ram_pct_avg"),
            func.avg(MetricaHardware.disk_usage_pct).label("disco_avg"),
            func.avg(MetricaHardware.network_latency_ms).label("red_avg"),
        )
        .filter(MetricaHardware.servidor_id == servidor_id, MetricaHardware.tiempo >= desde)
        .one()
    )
