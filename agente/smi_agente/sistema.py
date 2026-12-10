"""Servicios del sistema: unidades de systemd en Linux y servicios de Windows."""
import platform
import re

import psutil

from .comun import ES_WINDOWS, NoInstalado, ejecutar


# systemd y Windows nombran los estados de forma distinta: el backend recibe siempre estos
ESTADOS_SYSTEMD = {
    "active": "activo", "inactive": "detenido", "failed": "fallido", "activating": "iniciando",
    "deactivating": "deteniendo", "reloading": "recargando", "refreshing": "recargando", "maintenance": "recargando",
}
ARRANQUE_SYSTEMD = {
    "enabled": "automatico", "enabled-runtime": "automatico",
    "disabled": "manual", "static": "manual", "indirect": "manual", "generated": "manual",
    "transient": "manual", "alias": "manual", "linked": "manual", "linked-runtime": "manual",
    "masked": "deshabilitado", "masked-runtime": "deshabilitado",
}
ESTADOS_WINDOWS = {
    "running": "activo", "stopped": "detenido", "start_pending": "iniciando", "continue_pending": "iniciando",
    "stop_pending": "deteniendo", "pause_pending": "deteniendo", "paused": "pausado",
}
ARRANQUE_WINDOWS = {"automatic": "automatico", "manual": "manual", "disabled": "deshabilitado"}


def _systemctl(*argumentos: str) -> list[str]:
    salida = ejecutar(["systemctl", *argumentos, "--type=service", "--no-legend", "--no-pager", "--plain"],
                      entorno_extra={"SYSTEMD_COLORS": "0"})
    return [linea for linea in salida.splitlines() if linea.strip()]


def servicios_systemd() -> list[dict]:
    """Servicios cargados (con su estado) más los instalados que se pueden habilitar."""
    arranques = {}
    for linea in _systemctl("list-unit-files"):
        partes = linea.split()
        if len(partes) >= 2:
            arranques[partes[0]] = partes[1]

    servicios = {}
    for linea in _systemctl("list-units", "--all"):
        partes = linea.split(None, 4)
        if partes and partes[0] == "●":  # Algunas versiones marcan así las unidades con problemas
            partes = linea.split(None, 5)[1:]
        if len(partes) < 4 or partes[1] == "not-found" or not partes[0].endswith(".service"):
            continue
        unidad, estado = partes[0], ESTADOS_SYSTEMD.get(partes[2])
        if estado is None:
            continue
        plantilla = re.sub(r"@[^.]*\.service$", "@.service", unidad)  # getty@tty1 -> getty@
        servicios[unidad] = {
            "origen": "sistema",
            "nombre": unidad.removesuffix(".service"),
            "descripcion": partes[4] if len(partes) > 4 else None,
            "estado": estado,
            "arranque": ARRANQUE_SYSTEMD.get(arranques.get(unidad) or arranques.get(plantilla, "")),
        }

    # Instalados pero sin cargar (p. ej. un redis deshabilitado). Se omiten los auxiliares
    # "static" y las plantillas, que no son servicios que alguien quiera vigilar.
    for unidad, estado_fichero in arranques.items():
        if unidad in servicios or "@" in unidad or estado_fichero not in ("enabled", "disabled", "masked"):
            continue
        servicios[unidad] = {
            "origen": "sistema",
            "nombre": unidad.removesuffix(".service"),
            "descripcion": None,
            "estado": "detenido",
            "arranque": ARRANQUE_SYSTEMD[estado_fichero],
        }
    return sorted(servicios.values(), key=lambda servicio: servicio["nombre"].lower())


def servicios_windows() -> list[dict]:
    servicios = []
    for servicio in psutil.win_service_iter():
        try:
            datos = servicio.as_dict()
        except (psutil.Error, OSError):  # Servicios protegidos o que desaparecen mientras se leen
            continue
        estado = ESTADOS_WINDOWS.get(datos.get("status"))
        if estado:
            servicios.append({
                "origen": "sistema",
                "nombre": datos["name"],
                "descripcion": datos.get("display_name") or None,
                "estado": estado,
                "arranque": ARRANQUE_WINDOWS.get(datos.get("start_type")),
            })
    return sorted(servicios, key=lambda servicio: servicio["nombre"].lower())


def leer() -> list[dict]:
    if ES_WINDOWS:
        return servicios_windows()
    if platform.system().lower() == "linux":
        return servicios_systemd()
    raise NoInstalado("solo se admiten Linux con systemd y Windows")
