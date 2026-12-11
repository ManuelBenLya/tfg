"""
Mantenimiento periódico de la base de datos: retención de datos.

Cada agente inserta una lectura cada ~6 segundos (unas 14.000 al día por servidor), así que
sin limpieza la tabla de métricas crece sin límite y acaba llenando el espacio del plan
gratuito de la base de datos. Se borran:
  - las métricas con más de RETENCION_METRICAS_DIAS días;
  - las alertas YA RESUELTAS con más de RETENCION_ALERTAS_DIAS días (las activas nunca);
  - los registros de auditoría con más de RETENCION_AUDITORIA_DIAS días.

La limpieza se hace desde la aplicación (y no con una política de TimescaleDB) para que
funcione igual con TimescaleDB que con un PostgreSQL normal, como el de Supabase.
"""
import asyncio
import logging
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.tiempo import ahora_utc
from app.db.database import SessionLocal
from app.models.models import Alerta, MetricaHardware, RegistroAuditoria

logger = logging.getLogger("uvicorn.error")


def purgar_datos_antiguos(db: Session, ahora: datetime | None = None) -> dict:
    """Borra los datos que superan el periodo de retención. Devuelve cuántas filas borró."""
    ahora = ahora or ahora_utc()
    resultado = {"metricas": 0, "alertas": 0, "auditoria": 0}

    if settings.RETENCION_METRICAS_DIAS > 0:
        # metricas_hardware.tiempo se guarda en UTC sin zona horaria
        limite = (ahora - timedelta(days=settings.RETENCION_METRICAS_DIAS)).replace(tzinfo=None)
        resultado["metricas"] = (
            db.query(MetricaHardware)
            .filter(MetricaHardware.tiempo < limite)
            .delete(synchronize_session=False)
        )

    if settings.RETENCION_ALERTAS_DIAS > 0:
        limite = ahora - timedelta(days=settings.RETENCION_ALERTAS_DIAS)
        resultado["alertas"] = (
            db.query(Alerta)
            .filter(Alerta.estado == "resuelta", Alerta.tiempo < limite)
            .delete(synchronize_session=False)
        )

    if settings.RETENCION_AUDITORIA_DIAS > 0:
        limite = ahora - timedelta(days=settings.RETENCION_AUDITORIA_DIAS)
        resultado["auditoria"] = (
            db.query(RegistroAuditoria)
            .filter(RegistroAuditoria.momento < limite)
            .delete(synchronize_session=False)
        )

    db.commit()
    return resultado


def _ejecutar_purga() -> None:
    db = SessionLocal()
    try:
        borrado = purgar_datos_antiguos(db)
        if any(borrado.values()):
            logger.info(
                f"Retención de datos: {borrado['metricas']} métricas, {borrado['alertas']} alertas "
                f"resueltas y {borrado['auditoria']} registros de auditoría eliminados"
            )
    except Exception as e:
        db.rollback()
        logger.error(f"Error en el mantenimiento de la base de datos: {e}")
    finally:
        db.close()


async def bucle_mantenimiento() -> None:
    """Tarea de fondo: primera limpieza al minuto de arrancar y después cada N horas."""
    await asyncio.sleep(60)
    while True:
        await asyncio.to_thread(_ejecutar_purga)
        await asyncio.sleep(max(1, settings.MANTENIMIENTO_INTERVALO_HORAS) * 3600)
