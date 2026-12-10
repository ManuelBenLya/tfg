"""
Reglas de alerta de un servidor: límite de aviso y crítico de cada métrica y duración.
Las usan el motor de alertas, el informe PDF y los umbrales dinámicos.
"""
from app.models.models import Servidor

# (aviso, crítico) si el servidor no tiene el límite configurado. CPU, RAM y disco en %; red en ms
LIMITES_POR_DEFECTO = {"cpu": (80.0, 95.0), "ram": (85.0, 95.0), "disco": (85.0, 95.0), "red": (300.0, 1000.0)}
DURACION_POR_DEFECTO = 5  # minutos


def limites(servidor: Servidor, metrica: str) -> tuple[float, float]:
    """(aviso, crítico). "is None" y no "or": un límite configurado a 0 es un valor válido."""
    aviso_defecto, critico_defecto = LIMITES_POR_DEFECTO[metrica]
    critico = getattr(servidor, f"umbral_{metrica}", None)
    critico = critico_defecto if critico is None else critico
    aviso = getattr(servidor, f"aviso_{metrica}", None)
    aviso = min(aviso_defecto, critico) if aviso is None else min(aviso, critico)
    return aviso, critico


def duracion(servidor: Servidor) -> int:
    """Minutos que debe mantenerse un problema para alertar (y la normalidad para resolverlo)."""
    return servidor.alerta_duracion_min or DURACION_POR_DEFECTO
