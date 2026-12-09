"""
Motor de alertas por umbrales.

Separado en tres piezas para que sea fácil de probar:
  - detectar_incidencias(): función pura que compara una lectura con los umbrales.
  - evaluar_umbrales_y_alertar(): persiste las alertas (con debouncing) usando la sesión recibida.
  - evaluar_umbrales_y_alertar_bg(): envoltorio para BackgroundTasks, que abre su propia sesión.
"""
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.db.database import SessionLocal
from app.models.models import Alerta, Servidor
from app.services.notificador import enviar_notificaciones_alerta

logger = logging.getLogger("uvicorn.error")

VENTANA_DEBOUNCE = timedelta(minutes=15)

UMBRALES_POR_DEFECTO = {
    "cpu": 90.0,
    "ram": 90.0,  # % de RAM en uso (antes eran MB absolutos)
    "disco": 90.0,
    "red": 500.0,
}

# Cada categoría tiene un prefijo de mensaje fijo: sirve para identificar la categoría
# de una alerta existente al aplicar el debouncing (sin necesitar una columna nueva en BD).
PREFIJOS = {
    "cpu": "Uso de CPU crítico",
    "ram": "Consumo de RAM elevado",
    "disco": "Espacio en disco casi lleno",
    "red": "Latencia de red inusual",
}


def _umbral(valor: float | None, categoria: str) -> float:
    # "is None" y no "or": un umbral configurado a 0 es un valor válido
    return valor if valor is not None else UMBRALES_POR_DEFECTO[categoria]


def porcentaje_ram(metrica: dict) -> float | None:
    """
    % de RAM en uso. El umbral de RAM es un porcentaje: un valor absoluto en MB no servía
    (en una máquina de 8 GB nunca saltaba y en una de 64 GB saltaba siempre).
    Devuelve None si el agente no envía la RAM total (agentes antiguos): no se evalúa.
    """
    usada = metrica.get("ram_usage_mb")
    total = metrica.get("ram_total_mb")
    if usada is None or not total:
        return None
    return round(usada * 100.0 / total, 2)


def detectar_incidencias(metrica: dict, servidor: Servidor) -> list[tuple[str, str]]:
    """
    Devuelve una lista de (categoria, mensaje) con TODAS las métricas que igualan
    o superan su umbral. Antes se usaba if/elif y solo se detectaba la primera,
    de modo que una CPU alta sostenida ocultaba las alertas de disco, RAM o red.
    """
    umbral_cpu = _umbral(servidor.umbral_cpu, "cpu")
    umbral_ram = _umbral(servidor.umbral_ram, "ram")
    umbral_disco = _umbral(servidor.umbral_disco, "disco")
    umbral_red = _umbral(servidor.umbral_red, "red")

    cpu = metrica.get("cpu_usage_pct")
    ram = porcentaje_ram(metrica)
    disco = metrica.get("disk_usage_pct")
    red = metrica.get("network_latency_ms")

    incidencias = []
    if cpu is not None and cpu >= umbral_cpu:
        incidencias.append(("cpu", f"{PREFIJOS['cpu']}: {cpu}% (Supera el umbral de {umbral_cpu}%)"))
    if ram is not None and ram >= umbral_ram:
        incidencias.append(("ram", f"{PREFIJOS['ram']}: {ram}% (Supera el umbral de {umbral_ram}%)"))
    if disco is not None and disco >= umbral_disco:
        incidencias.append(("disco", f"{PREFIJOS['disco']}: {disco}% (Supera el umbral de {umbral_disco}%)"))
    if red is not None and red >= umbral_red:
        incidencias.append(("red", f"{PREFIJOS['red']}: {red}ms (Supera el umbral de {umbral_red}ms)"))
    return incidencias


def _en_utc(momento: datetime) -> datetime:
    # PostgreSQL devuelve timestamps aware, pero SQLite (en tests) los devuelve naive
    if momento.tzinfo is None:
        return momento.replace(tzinfo=timezone.utc)
    return momento.astimezone(timezone.utc)


def _hay_alerta_reciente(db: Session, servidor_id, categoria: str) -> bool:
    """Debouncing por categoría: ¿existe ya una alerta de esta categoría en los últimos 15 minutos?"""
    ultima = (
        db.query(Alerta)
        .filter(Alerta.servidor_id == servidor_id, Alerta.mensaje.like(f"{PREFIJOS[categoria]}%"))
        .order_by(Alerta.tiempo.desc())
        .first()
    )
    if not ultima or ultima.tiempo is None:
        return False
    return datetime.now(timezone.utc) - _en_utc(ultima.tiempo) < VENTANA_DEBOUNCE


def evaluar_umbrales_y_alertar(db: Session, metrica: dict, servidor_id) -> list[Alerta]:
    """
    Crea una alerta por cada categoría que supere su umbral y no tenga otra alerta
    reciente, y envía una única notificación con todas las alertas nuevas.
    Devuelve las alertas creadas.
    """
    servidor = db.query(Servidor).filter(Servidor.id == servidor_id).first()
    if not servidor:
        return []

    nuevas = [
        Alerta(servidor_id=servidor.id, mensaje=mensaje, leida=False)
        for categoria, mensaje in detectar_incidencias(metrica, servidor)
        if not _hay_alerta_reciente(db, servidor.id, categoria)
    ]
    if not nuevas:
        return []

    db.add_all(nuevas)
    db.commit()

    try:
        enviar_notificaciones_alerta(db, servidor, "\n".join(a.mensaje for a in nuevas))
    except Exception as e:
        logger.error(f"Error al enviar notificaciones: {e}")

    return nuevas


def evaluar_umbrales_y_alertar_bg(metrica: dict, servidor_id) -> None:
    """
    Tarea en segundo plano. Usa su propia sesión de BD porque se ejecuta
    fuera del ciclo de vida de la request.
    """
    db = SessionLocal()
    try:
        evaluar_umbrales_y_alertar(db, metrica, servidor_id)
    finally:
        db.close()
