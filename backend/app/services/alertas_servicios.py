"""Envío en segundo plano de las notificaciones de los servicios vigilados."""
import logging

from app.crud.alerta import EventoAlerta
from app.db.database import SessionLocal
from app.models.models import Servidor
from app.services.notificador import enviar_notificaciones_alerta

logger = logging.getLogger("uvicorn.error")


def notificar_alertas_servicios_bg(servidor_id, eventos: list[EventoAlerta]) -> None:
    """Tarea de BackgroundTasks: abre su propia sesión porque se ejecuta tras la respuesta."""
    db = SessionLocal()
    try:
        servidor = db.get(Servidor, servidor_id)
        if servidor:
            enviar_notificaciones_alerta(db, servidor, eventos)
    except Exception as error:
        logger.error(f"Error al notificar alertas de servicios: {error}")
    finally:
        db.close()
