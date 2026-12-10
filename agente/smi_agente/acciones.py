"""
Acciones remotas sobre servicios: reiniciar, parar y arrancar.

Desactivadas por defecto: el agente solo las anuncia (y las acepta) si se ejecuta con
--permitir-acciones. Además:
  * solo actúa sobre servicios de su propia lista actual, con las acciones que él mismo anunció;
  * nunca toca servicios cuya caída dejaría el servidor inaccesible o sin agente (lista de abajo);
  * ejecuta los comandos con listas de argumentos, nunca a través de una shell, y valida los
    nombres para que no puedan interpretarse como opciones.

Permisos necesarios: systemd, ejecutar el agente como root; Docker, el grupo "docker";
Kubernetes, el ClusterRole smi-agente-acciones (agente/kubernetes/smi-agente-rbac.yaml).
"""
import fnmatch
import re

from .cluster import ANOTACION_REPLICAS, ESPACIOS_SISTEMA, TIPOS
from .comun import ES_WINDOWS, ServiciosNoDisponibles, ejecutar

ACCIONES = ("reiniciar", "parar", "arrancar")
VERBO = {"reiniciar": "restart", "parar": "stop", "arrancar": "start"}

# Servicios del sistema que nunca se gestionan desde el panel
NO_TOCAR_SISTEMA = (
    "ssh", "sshd", "openssh*", "dropbear",  # acceso remoto
    "dbus", "dbus-*", "systemd-*", "user@*", "getty@*", "serial-getty@*", "polkit", "init",  # base del sistema
    "NetworkManager", "networking", "network", "wpa_supplicant", "iwd",  # red
    "docker", "containerd", "kubelet", "k3s", "k3s-agent", "rke2-*", "crio",  # contenedores y clúster
    "smi-agente*", "smi_agente*",  # el propio agente
)
TIMEOUT_ACCION = 150  # systemd espera hasta 90 s por defecto a que un servicio se detenga
MAX_REPLICAS_RESTAURAR = 1000

_NOMBRE_UNIDAD = re.compile(r"[A-Za-z0-9][A-Za-z0-9@._:\\-]*")
_ID_CONTENEDOR = re.compile(r"[0-9a-f]{12,64}")
_NOMBRE_K8S = re.compile(r"[a-z0-9]([-a-z0-9.]*[a-z0-9])?")


class AccionFallida(Exception):
    """La acción no se ha podido completar; el mensaje se muestra en el panel."""


def unidad_propia() -> str | None:
    """Nombre de la unidad de systemd del propio agente, si se ejecuta como servicio."""
    try:
        with open("/proc/self/cgroup", encoding="utf-8") as fichero:
            for linea in fichero:
                for parte in linea.strip().split("/"):
                    if parte.endswith(".service"):
                        return parte.removesuffix(".service")
    except OSError:
        pass
    return None


def anunciables(servicio: dict, unidad_agente: str | None = None) -> list[str]:
    """Acciones que el agente ofrece sobre un servicio de su lista."""
    origen, nombre = servicio.get("origen"), servicio.get("nombre", "")
    if origen == "sistema":
        if ES_WINDOWS or nombre == unidad_agente or not _NOMBRE_UNIDAD.fullmatch(nombre):
            return []  # En Windows, por ahora, solo se vigila
        if any(fnmatch.fnmatchcase(nombre, patron) for patron in NO_TOCAR_SISTEMA):
            return []
        return list(ACCIONES)
    if origen == "docker":
        ids = servicio.get("_ids") or []
        return list(ACCIONES) if ids and all(_ID_CONTENEDOR.fullmatch(i) for i in ids) else []
    if origen == "kubernetes":
        kube = servicio.get("_kube") or {}
        if kube.get("espacio") in ESPACIOS_SISTEMA or not _referencia_valida(kube):
            return []
        return ["reiniciar"] if kube.get("tipo") == "daemonset" else list(ACCIONES)
    return []


def _referencia_valida(kube: dict) -> bool:
    return (kube.get("tipo") in TIPOS.values()
            and all(_NOMBRE_K8S.fullmatch(str(kube.get(campo) or "")) for campo in ("espacio", "nombre")))


def _sin_permiso(texto: str) -> bool:
    texto = texto.lower()
    return any(p in texto for p in ("access denied", "interactive authentication required", "permission denied", "forbidden"))


def _ejecutar(comando: list[str], sin_permiso: str) -> str:
    try:
        return ejecutar(comando, timeout=TIMEOUT_ACCION)
    except ServiciosNoDisponibles as error:
        raise AccionFallida(sin_permiso if _sin_permiso(str(error)) else str(error)) from error


def _sistema(servicio: dict, accion: str) -> str:
    unidad = f"{servicio['nombre']}.service"
    _ejecutar(["systemctl", VERBO[accion], "--no-ask-password", "--", unidad],
              "sin permiso: el agente debe ejecutarse como root para gestionar servicios del sistema")
    return f"systemctl {VERBO[accion]} {unidad}: correcto"


def _docker(servicio: dict, accion: str) -> str:
    ids = servicio["_ids"]
    _ejecutar(["docker", VERBO[accion], "--", *ids],
              "sin permiso para usar Docker: añade el usuario del agente al grupo «docker»")
    return f"docker {VERBO[accion]}: {len(ids)} {'contenedor' if len(ids) == 1 else 'contenedores'}"


def _kubernetes(servicio: dict, accion: str, contexto: str | None) -> str:
    kube = servicio["_kube"]
    referencia = f"{kube['tipo']}/{kube['nombre']}"
    base = ["kubectl", *(["--context", contexto] if contexto else []), "-n", kube["espacio"]]
    sin_permiso = "la cuenta de Kubernetes no tiene permiso para modificar workloads (ClusterRole smi-agente-acciones)"
    deseadas = int((servicio.get("detalle") or {}).get("deseadas") or 0)

    if accion == "reiniciar":
        _ejecutar([*base, "rollout", "restart", referencia], sin_permiso)
        return "rollout restart lanzado: los pods se renuevan poco a poco"
    if accion == "parar":
        if deseadas == 0:
            return "ya estaba parado (0 réplicas)"
        # Se guardan las réplicas en una anotación para que "arrancar" las restaure
        _ejecutar([*base, "annotate", referencia, f"{ANOTACION_REPLICAS}={deseadas}", "--overwrite"], sin_permiso)
        _ejecutar([*base, "scale", referencia, "--replicas=0"], sin_permiso)
        return f"escalado a 0 réplicas (tenía {deseadas})"
    if deseadas > 0:
        return f"ya estaba en marcha ({deseadas} réplicas)"
    try:
        replicas = int(kube.get("replicas_previas") or 1)
    except ValueError:
        replicas = 1
    replicas = min(max(replicas, 1), MAX_REPLICAS_RESTAURAR)
    _ejecutar([*base, "scale", referencia, f"--replicas={replicas}"], sin_permiso)
    _ejecutar([*base, "annotate", referencia, f"{ANOTACION_REPLICAS}-"], sin_permiso)
    return f"escalado a {replicas} {'réplica' if replicas == 1 else 'réplicas'}"


def ejecutar_accion(servicio: dict, accion: str, kube_contexto: str | None = None) -> str:
    """Ejecuta la acción y devuelve un resumen; lanza AccionFallida si no se puede."""
    if accion not in ACCIONES:
        raise AccionFallida(f"acción desconocida: {accion}")
    origen = servicio.get("origen")
    if origen == "sistema":
        return _sistema(servicio, accion)
    if origen == "docker":
        return _docker(servicio, accion)
    if origen == "kubernetes":
        return _kubernetes(servicio, accion, kube_contexto)
    raise AccionFallida(f"no se pueden ejecutar acciones sobre servicios de origen {origen}")
