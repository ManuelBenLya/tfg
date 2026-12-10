"""
Contenedores de Docker, agrupados por servicio de Compose.

Se usa la CLI de docker (igual que systemctl para el sistema), así no hace falta ninguna
dependencia y funciona igual con Docker Engine en Linux que con Docker Desktop en Windows.
Los contenedores de Compose se agrupan como "proyecto/servicio": las réplicas tienda-web-1 y
tienda-web-2 son un solo servicio "tienda/web". El resto se identifica por su nombre.
"""
import json

from .comun import FuenteParada, NoInstalado, ServiciosNoDisponibles, ejecutar

ETIQUETA_PROYECTO = "com.docker.compose.project"
ETIQUETA_SERVICIO = "com.docker.compose.service"
ETIQUETA_PUNTUAL = "com.docker.compose.oneoff"  # Contenedores de "docker compose run": no son servicios

ARRANQUE_REINICIO = {"always": "automatico", "unless-stopped": "automatico", "on-failure": "automatico", "no": "manual", "": "manual"}
EN_MARCHA = {"activo", "degradado", "iniciando"}
LOTE_INSPECT = 100


def estado_contenedor(estado: dict) -> str:
    """Estado de un contenedor a partir de State de docker inspect."""
    situacion = (estado.get("Status") or "").lower()
    salud = ((estado.get("Health") or {}).get("Status") or "").lower()
    if situacion == "running":
        if salud == "unhealthy":
            return "degradado"
        return "iniciando" if salud == "starting" else "activo"
    if situacion == "restarting":
        return "iniciando"
    if situacion == "paused":
        return "pausado"
    if situacion == "removing":
        return "deteniendo"
    if situacion == "dead" or (situacion == "exited" and (estado.get("ExitCode") or 0) != 0) or estado.get("OOMKilled"):
        return "fallido"
    return "detenido"  # created, o exited con código 0


def estado_grupo(estados: list[str]) -> str:
    """Estado de un servicio con varias réplicas."""
    unicos = set(estados)
    if len(unicos) == 1:
        return estados[0]
    if not unicos & EN_MARCHA:
        if "fallido" in unicos:
            return "fallido"
        return "pausado" if unicos == {"pausado"} else "detenido"
    if unicos <= {"activo", "iniciando"}:
        return "iniciando"
    return "degradado"  # Unas réplicas funcionan y otras no


def _imagen(contenedor: dict) -> str:
    imagen = (contenedor.get("Config") or {}).get("Image") or ""
    # Contenedores creados a partir de una imagen sin etiqueta: basta con el principio del hash
    return imagen[:19] if imagen.startswith("sha256:") else imagen


def interpretar(inspeccion: list[dict]) -> list[dict]:
    """Convierte la salida de docker inspect en la lista de servicios para el backend."""
    grupos: dict[str, list[dict]] = {}
    proyectos: dict[str, str] = {}
    for contenedor in inspeccion:
        config = contenedor.get("Config") or {}
        etiquetas = config.get("Labels") or {}
        if str(etiquetas.get(ETIQUETA_PUNTUAL, "")).lower() == "true":
            continue
        proyecto, servicio = etiquetas.get(ETIQUETA_PROYECTO), etiquetas.get(ETIQUETA_SERVICIO)
        if proyecto and servicio:
            nombre = f"{proyecto}/{servicio}"
            proyectos[nombre] = proyecto
        else:
            nombre = (contenedor.get("Name") or contenedor.get("Id", "")[:12]).lstrip("/")
        if nombre:
            grupos.setdefault(nombre, []).append(contenedor)

    servicios = []
    for nombre, contenedores in grupos.items():
        estados = [estado_contenedor(c.get("State") or {}) for c in contenedores]
        estado = estado_grupo(estados)
        imagenes = sorted({_imagen(c) for c in contenedores} - {""})
        politicas = {((c.get("HostConfig") or {}).get("RestartPolicy") or {}).get("Name", "") for c in contenedores}
        detalle = {
            "imagen": ", ".join(imagenes) or None,
            "en_marcha": sum(e in EN_MARCHA for e in estados),
            "total": len(contenedores),
            "reinicios": sum(int(c.get("RestartCount") or 0) for c in contenedores),
        }
        # Un contenedor parado conserva el último resultado del healthcheck: solo cuenta si está en marcha
        salud = sorted({((c.get("State") or {}).get("Health") or {}).get("Status") for c in contenedores
                        if (c.get("State") or {}).get("Status") == "running"} - {None})
        if salud:
            detalle["salud"] = ", ".join(salud)
        if estado in ("fallido", "detenido"):
            codigos = sorted({int((c.get("State") or {}).get("ExitCode") or 0) for c in contenedores})
            detalle["codigo_salida"] = codigos[-1]
            if any((c.get("State") or {}).get("OOMKilled") for c in contenedores):
                detalle["motivo"] = "sin memoria (OOMKilled)"
        proyecto = proyectos.get(nombre)
        servicios.append({
            "origen": "docker",
            "nombre": nombre[:255],
            "descripcion": f"Compose «{proyecto}» · {detalle['imagen']}" if proyecto else detalle["imagen"],
            "estado": estado,
            "arranque": ARRANQUE_REINICIO.get(politicas.pop() if len(politicas) == 1 else "always", "manual"),
            "detalle": detalle,
            # Uso interno del agente (no se envía): contenedores del servicio, para las acciones
            "_ids": [c.get("Id") for c in contenedores if c.get("Id")],
        })
    return sorted(servicios, key=lambda s: s["nombre"].lower())


def _docker(*argumentos: str, codigos_validos=(0,)) -> str:
    try:
        return ejecutar(["docker", *argumentos], timeout=30, codigos_validos=codigos_validos)
    except NoInstalado:
        raise
    except ServiciosNoDisponibles as error:
        motivo = str(error)
        texto = motivo.lower()
        if "permission denied" in texto:
            raise ServiciosNoDisponibles("sin permiso para usar Docker: añade el usuario del agente al grupo «docker»") from error
        if "cannot connect to the docker daemon" in texto or "error during connect" in texto or "is the docker daemon running" in texto:
            raise FuenteParada("el servicio de Docker no está en marcha") from error
        raise


def leer() -> list[dict]:
    ids = _docker("ps", "--all", "--quiet", "--no-trunc").split()
    inspeccion = []
    for inicio in range(0, len(ids), LOTE_INSPECT):
        # Código 1: algún contenedor desapareció entre ps e inspect; los demás vienen igualmente
        salida = _docker("inspect", *ids[inicio:inicio + LOTE_INSPECT], codigos_validos=(0, 1))
        try:
            inspeccion.extend(json.loads(salida or "[]"))
        except ValueError as error:
            raise ServiciosNoDisponibles("docker inspect devolvió una respuesta que no se entiende") from error
    return interpretar(inspeccion)
