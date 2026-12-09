"""
Utilidades de fecha y hora.

Criterio del proyecto: todas las fechas se guardan en UTC. La columna `tiempo` de las
métricas es `timestamp without time zone` (necesario para la hypertable y el continuous
aggregate ya creados), así que se guarda en UTC "sin etiqueta" y la API la devuelve SIEMPRE
con zona horaria explícita (+00:00). Así el navegador la convierte bien a la hora local;
antes se devolvía sin zona y el navegador la interpretaba como hora local (1-2 h de desfase).
"""
from datetime import datetime, timezone
from typing import Annotated

from pydantic import PlainSerializer


def ahora_utc() -> datetime:
    """Instante actual en UTC, con zona horaria."""
    return datetime.now(timezone.utc)


def a_utc(momento: datetime) -> datetime:
    """Convierte a UTC con zona horaria. Un datetime sin zona se interpreta como UTC."""
    if momento.tzinfo is None:
        return momento.replace(tzinfo=timezone.utc)
    return momento.astimezone(timezone.utc)


def a_utc_sin_zona(momento: datetime) -> datetime:
    """UTC sin zona horaria, el formato de la columna `metricas_hardware.tiempo`."""
    return a_utc(momento).replace(tzinfo=None)


def _serializar(momento: datetime) -> str:
    return a_utc(momento).isoformat()


# Tipo para los esquemas de respuesta: serializa siempre con "+00:00"
FechaUTC = Annotated[datetime, PlainSerializer(_serializar, return_type=str)]
