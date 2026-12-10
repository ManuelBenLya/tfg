from datetime import datetime, timedelta

from sqlalchemy import Integer, and_, cast, func, literal_column
from sqlalchemy.orm import Session

from app.core.tiempo import a_utc_sin_zona, ahora_utc
from app.models.models import MetricaHardware
from app.schemas.metrica import MetricaCreate

# Rangos que ofrece el panel y tamaño del intervalo con el que se agregan.
# Así cada gráfica recibe ~100-170 puntos sea cual sea el rango, en lugar de descargar
# todas las lecturas (una cada ~6 s: unas 100.000 por servidor en 7 días).
RANGOS = {
    "15m": (timedelta(minutes=15), 10),
    "1h": (timedelta(hours=1), 30),
    "24h": (timedelta(hours=24), 600),
    "7d": (timedelta(days=7), 3600),
}
RANGO_POR_DEFECTO = "1h"


def create_metrica(db: Session, metrica: MetricaCreate, servidor_id) -> MetricaHardware:
    """Inserta una nueva lectura de hardware en la tabla de series temporales (siempre en UTC)."""
    ahora = ahora_utc()
    tiempo = metrica.tiempo
    # Sin timestamp, o con uno en el futuro (reloj del agente desajustado): hora del servidor
    if tiempo is None or a_utc_sin_zona(tiempo) > a_utc_sin_zona(ahora) + timedelta(minutes=1):
        tiempo = ahora

    db_metrica = MetricaHardware(
        tiempo=a_utc_sin_zona(tiempo),
        servidor_id=servidor_id,
        cpu_usage_pct=metrica.cpu_usage_pct,
        ram_usage_mb=metrica.ram_usage_mb,
        ram_total_mb=metrica.ram_total_mb,
        disk_usage_pct=metrica.disk_usage_pct,
        network_latency_ms=metrica.network_latency_ms,
        disk_os_gb=metrica.disk_os_gb,
        disk_db_gb=metrica.disk_db_gb,
        disk_logs_gb=metrica.disk_logs_gb,
        disk_free_gb=metrica.disk_free_gb,
        discos_json=metrica.discos_json,
    )

    db.add(db_metrica)
    db.commit()

    return db_metrica


def expresion_intervalo(db: Session, segundos: int):
    """
    Inicio del intervalo al que pertenece cada lectura, en segundos desde 1970 (UTC).
    El tamaño se inserta como literal: si fuera un parámetro, PostgreSQL vería dos
    parámetros distintos en SELECT y GROUP BY y rechazaría la consulta.
    """
    tam = literal_column(str(int(segundos)))
    if db.get_bind().dialect.name == "postgresql":
        return func.floor(func.extract("epoch", MetricaHardware.tiempo) / tam) * tam
    # SQLite (tests): strftime('%s') devuelve los segundos desde 1970. "//" es la división
    # entera: con "/" SQLAlchemy 2 divide con decimales y cada lectura quedaría en su intervalo
    return (cast(func.strftime("%s", MetricaHardware.tiempo), Integer) // tam) * tam


def serie_agregada(db: Session, servidor_ids: list, rango: str) -> tuple[int, list[dict]]:
    """
    Devuelve (tamaño_intervalo, puntos): la media de cada métrica por intervalo de tiempo,
    calculada en la base de datos. Si hay varios servidores, cada punto es la media de todos.
    """
    duracion, segundos = RANGOS.get(rango, RANGOS[RANGO_POR_DEFECTO])
    return segundos, serie_desde(db, servidor_ids, ahora_utc() - duracion, segundos)


def serie_desde(db: Session, servidor_ids: list, desde: datetime, segundos: int) -> list[dict]:
    """
    Media de cada métrica por intervalos de `segundos` desde `desde` (también la usan los
    informes PDF). Solo devuelve los intervalos con lecturas.
    """
    if not servidor_ids:
        return []

    desde = a_utc_sin_zona(desde)
    intervalo = expresion_intervalo(db, segundos).label("intervalo")
    ram_pct = MetricaHardware.ram_usage_mb * 100.0 / func.nullif(MetricaHardware.ram_total_mb, 0)

    filas = (
        db.query(
            intervalo,
            func.avg(MetricaHardware.cpu_usage_pct).label("cpu"),
            func.avg(MetricaHardware.ram_usage_mb).label("ram_mb"),
            func.avg(ram_pct).label("ram_pct"),
            func.avg(MetricaHardware.disk_usage_pct).label("disco"),
            # AVG ignora los NULL: las lecturas sin latencia no cuentan como 0 ms
            func.avg(MetricaHardware.network_latency_ms).label("red"),
            func.count().label("muestras"),
        )
        .filter(MetricaHardware.servidor_id.in_(servidor_ids), MetricaHardware.tiempo >= desde)
        .group_by(intervalo)
        .order_by(intervalo)
        .all()
    )

    def redondear(valor, decimales=2):
        return None if valor is None else round(float(valor), decimales)

    return [
        {
            "tiempo": datetime.fromtimestamp(int(fila.intervalo), tz=ahora_utc().tzinfo),
            "cpu_usage_pct": redondear(fila.cpu),
            "ram_usage_mb": redondear(fila.ram_mb),
            "ram_usage_pct": redondear(fila.ram_pct),
            "disk_usage_pct": redondear(fila.disco),
            "network_latency_ms": redondear(fila.red),
            "muestras": fila.muestras,
        }
        for fila in filas
    ]


def ultimas_por_servidor(db: Session, servidor_ids: list) -> list[MetricaHardware]:
    """Última lectura de cada servidor (para el desglose de discos y los valores actuales)."""
    if not servidor_ids:
        return []
    ultimos = (
        db.query(MetricaHardware.servidor_id, func.max(MetricaHardware.tiempo).label("ultimo"))
        .filter(MetricaHardware.servidor_id.in_(servidor_ids))
        .group_by(MetricaHardware.servidor_id)
        .subquery()
    )
    return (
        db.query(MetricaHardware)
        .join(
            ultimos,
            and_(
                MetricaHardware.servidor_id == ultimos.c.servidor_id,
                MetricaHardware.tiempo == ultimos.c.ultimo,
            ),
        )
        .all()
    )


def get_metricas_por_servidor(db: Session, servidor_id, limit: int = 50):
    """Extrae las últimas N métricas de un servidor, ordenadas de más reciente a más antigua."""
    return (
        db.query(MetricaHardware)
        .filter(MetricaHardware.servidor_id == servidor_id)
        .order_by(MetricaHardware.tiempo.desc())
        .limit(limit)
        .all()
    )
