"""
Workloads de Kubernetes: deployments, statefulsets y daemonsets.

Los workloads son del clúster, no de una máquina: el clúster se da de alta en SMI como un
servidor más y un solo agente lo informa con --kubernetes (así no se duplican los datos si hay
agente en cada nodo). Se usa kubectl, que toma el kubeconfig habitual o, dentro del clúster,
la cuenta de servicio del pod. Una sola llamada por minuto trae workloads y pods.

Nombre de cada servicio: espacio/tipo/nombre, p. ej. "tienda/deployment/web".
"""
import json
from datetime import datetime, timedelta, timezone

from .comun import ServiciosNoDisponibles, ejecutar

TIPOS = {"Deployment": "deployment", "StatefulSet": "statefulset", "DaemonSet": "daemonset"}
ESPACIOS_SISTEMA = {"kube-system", "kube-public", "kube-node-lease"}

# Motivos de espera de un contenedor que indican un fallo (no un arranque normal)
MOTIVOS_FALLO = {
    "CrashLoopBackOff", "ImagePullBackOff", "ErrImagePull", "InvalidImageName", "CreateContainerConfigError",
    "CreateContainerError", "RunContainerError", "ErrImageNeverPull",
}
# Un contenedor que ha fallado al menos estas veces y la última hace poco se considera inestable,
# aunque en este instante esté en marcha (entre reinicio y reinicio parece sano unos segundos)
REINICIOS_INESTABLE = 3
VENTANA_INESTABLE = timedelta(minutes=10)
# Anotación en la que la acción "parar" guarda las réplicas para poder restaurarlas al arrancar
ANOTACION_REPLICAS = "smi.monitor/replicas-previas"


def _workload_del_pod(pod: dict) -> tuple[str, str, str] | None:
    """(espacio, tipo, nombre) del workload al que pertenece un pod, o None si no tiene."""
    metadatos = pod.get("metadata") or {}
    espacio = metadatos.get("namespace", "default")
    for dueno in metadatos.get("ownerReferences") or []:
        tipo, nombre = dueno.get("kind"), dueno.get("name", "")
        if tipo == "ReplicaSet":
            # El ReplicaSet de un deployment se llama <deployment>-<pod-template-hash>
            hash_plantilla = (metadatos.get("labels") or {}).get("pod-template-hash")
            if hash_plantilla and nombre.endswith(f"-{hash_plantilla}"):
                return espacio, "deployment", nombre[: -len(hash_plantilla) - 1]
            return None
        if tipo in ("StatefulSet", "DaemonSet"):
            return espacio, TIPOS[tipo], nombre
    return None


def _fecha(texto: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(texto.replace("Z", "+00:00")) if texto else None
    except ValueError:
        return None


def _resumen_pods(pods: list[dict], ahora: datetime | None = None) -> tuple[int, str | None, bool]:
    """Reinicios totales, motivo de fallo más relevante y si algún contenedor se reinicia sin parar."""
    ahora = ahora or datetime.now(timezone.utc)
    reinicios, motivo, inestable = 0, None, False
    for pod in pods:
        estado = pod.get("status") or {}
        for contenedor in (estado.get("containerStatuses") or []) + (estado.get("initContainerStatuses") or []):
            veces = int(contenedor.get("restartCount") or 0)
            reinicios += veces
            actual = contenedor.get("state") or {}
            espera = (actual.get("waiting") or {}).get("reason")
            terminado = actual.get("terminated") or {}
            anterior = (contenedor.get("lastState") or {}).get("terminated") or {}
            if espera in MOTIVOS_FALLO:
                motivo = motivo or espera
            elif terminado and int(terminado.get("exitCode") or 0) != 0:
                motivo = motivo or terminado.get("reason") or "Error"
            fin_anterior = _fecha(anterior.get("finishedAt"))
            if (veces >= REINICIOS_INESTABLE and int(anterior.get("exitCode") or 0) != 0
                    and fin_anterior and ahora - fin_anterior < VENTANA_INESTABLE):
                inestable = True
                motivo = motivo or ("OOMKilled" if anterior.get("reason") == "OOMKilled" else "se reinicia continuamente")
        for condicion in estado.get("conditions") or []:
            if condicion.get("type") == "PodScheduled" and condicion.get("status") == "False" and condicion.get("reason") == "Unschedulable":
                motivo = motivo or "Unschedulable"
    return reinicios, motivo, inestable


def _replicas(workload: dict) -> tuple[int, int, int, bool]:
    """(deseadas, listas, actualizadas, despliegue_atascado)."""
    tipo = workload.get("kind")
    spec, estado = workload.get("spec") or {}, workload.get("status") or {}
    if tipo == "DaemonSet":
        deseadas = int(estado.get("desiredNumberScheduled") or 0)
        return deseadas, int(estado.get("numberReady") or 0), int(estado.get("updatedNumberScheduled") or 0), False
    deseadas = int(spec.get("replicas", 1) if spec.get("replicas") is not None else 1)
    listas = int(estado.get("readyReplicas") or 0)
    actualizadas = int(estado.get("updatedReplicas") or 0)
    atascado = any(
        c.get("type") == "Progressing" and c.get("reason") == "ProgressDeadlineExceeded"
        for c in estado.get("conditions") or []
    )
    return deseadas, listas, actualizadas, atascado


def estado_workload(workload: dict, motivo: str | None, inestable: bool = False) -> str:
    deseadas, listas, actualizadas, atascado = _replicas(workload)
    metadatos, estado = workload.get("metadata") or {}, workload.get("status") or {}
    sin_observar = int(estado.get("observedGeneration") or 0) < int(metadatos.get("generation") or 0)
    if deseadas == 0:
        return "deteniendo" if listas > 0 else "detenido"
    problema = bool(motivo) or atascado
    if listas >= deseadas and actualizadas >= deseadas and not sin_observar:
        return "degradado" if inestable else "activo"
    if listas == 0:
        return "fallido" if problema else "iniciando"
    if problema:
        return "degradado"
    if actualizadas < deseadas or sin_observar:
        return "recargando"  # Despliegue en curso (p. ej. tras un rollout restart)
    return "degradado"


def interpretar(datos: dict, incluir_sistema: bool = False) -> list[dict]:
    """Convierte la salida de kubectl get ... -o json en la lista de servicios para el backend."""
    elementos = datos.get("items") or []
    pods: dict[tuple[str, str, str], list[dict]] = {}
    for elemento in elementos:
        if elemento.get("kind") == "Pod":
            dueno = _workload_del_pod(elemento)
            if dueno:
                pods.setdefault(dueno, []).append(elemento)

    servicios = []
    for workload in elementos:
        tipo = TIPOS.get(workload.get("kind"))
        if not tipo:
            continue
        metadatos = workload.get("metadata") or {}
        espacio, nombre = metadatos.get("namespace", "default"), metadatos.get("name", "")
        if not nombre or (espacio in ESPACIOS_SISTEMA and not incluir_sistema):
            continue
        reinicios, motivo, inestable = _resumen_pods(pods.get((espacio, tipo, nombre), []))
        deseadas, listas, _, atascado = _replicas(workload)
        estado = estado_workload(workload, motivo, inestable)
        contenedores = ((((workload.get("spec") or {}).get("template") or {}).get("spec") or {}).get("containers")) or []
        imagenes = ", ".join(dict.fromkeys(c.get("image", "") for c in contenedores if c.get("image")))
        detalle = {"listas": listas, "deseadas": deseadas, "reinicios": reinicios, "imagen": imagenes or None}
        if motivo or atascado:
            detalle["motivo"] = motivo or "despliegue atascado (ProgressDeadlineExceeded)"
        previas = (metadatos.get("annotations") or {}).get(ANOTACION_REPLICAS)
        servicios.append({
            "origen": "kubernetes",
            "nombre": f"{espacio}/{tipo}/{nombre}"[:255],
            "descripcion": f"{workload.get('kind')} · {imagenes}" if imagenes else workload.get("kind"),
            "estado": estado,
            "arranque": None,
            "detalle": detalle,
            # Uso interno del agente (no se envía): referencia para las acciones
            "_kube": {"espacio": espacio, "tipo": tipo, "nombre": nombre, "replicas_previas": previas},
        })
    return sorted(servicios, key=lambda s: s["nombre"].lower())


def kubectl(*argumentos: str, contexto: str | None = None, timeout: float = 30) -> str:
    comando = ["kubectl", *(["--context", contexto] if contexto else []), *argumentos]
    try:
        return ejecutar(comando, timeout=timeout)
    except ServiciosNoDisponibles as error:
        texto = str(error)
        if "forbidden" in texto.lower():
            raise ServiciosNoDisponibles(
                "la cuenta de Kubernetes no tiene permiso de lectura (aplica agente/kubernetes/smi-agente-rbac.yaml)"
            ) from error
        raise


def leer(contexto: str | None = None, incluir_sistema: bool = False) -> list[dict]:
    salida = kubectl("get", "deployments,statefulsets,daemonsets,pods", "--all-namespaces", "-o", "json",
                     "--request-timeout=20s", contexto=contexto)
    try:
        datos = json.loads(salida or "{}")
    except ValueError as error:
        raise ServiciosNoDisponibles("kubectl devolvió una respuesta que no se entiende") from error
    return interpretar(datos, incluir_sistema)
