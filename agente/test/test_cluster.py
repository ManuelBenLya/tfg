"""Interpretación de kubectl get deployments,statefulsets,daemonsets,pods -o json."""
from datetime import datetime, timedelta, timezone

import pytest

from smi_agente import cluster
from smi_agente.comun import ServiciosNoDisponibles


def deployment(nombre, deseadas=2, listas=2, actualizadas=None, espacio="tienda", generacion=1, observada=1,
               atascado=False, imagen="nginx:1.27", anotaciones=None):
    condiciones = [{"type": "Progressing", "reason": "ProgressDeadlineExceeded" if atascado else "NewReplicaSetAvailable"}]
    return {
        "kind": "Deployment",
        "metadata": {"name": nombre, "namespace": espacio, "generation": generacion, "annotations": anotaciones or {}},
        "spec": {"replicas": deseadas, "template": {"spec": {"containers": [{"name": "app", "image": imagen}]}}},
        "status": {"readyReplicas": listas, "updatedReplicas": deseadas if actualizadas is None else actualizadas,
                   "observedGeneration": observada, "conditions": condiciones},
    }


def pod(deploy, espacio="tienda", reinicios=0, espera=None, hash_plantilla="5d9f7c8b6", ultimo=None, sin_nodo=False,
        terminado=None, hace_min=None):
    estado_contenedor = {"waiting": {"reason": espera}} if espera else {"running": {}}
    if terminado is not None:
        estado_contenedor = {"terminated": {"reason": "Error", "exitCode": terminado}}
    contenedor = {"name": "app", "restartCount": reinicios, "state": estado_contenedor}
    if ultimo or hace_min is not None:
        fin = datetime.now(timezone.utc) - timedelta(minutes=hace_min or 0)
        contenedor["lastState"] = {"terminated": {"reason": ultimo or "Error", "exitCode": 1,
                                                  "finishedAt": fin.strftime("%Y-%m-%dT%H:%M:%SZ")}}
    estado = {"containerStatuses": [contenedor]}
    if sin_nodo:
        estado = {"conditions": [{"type": "PodScheduled", "status": "False", "reason": "Unschedulable"}]}
    return {
        "kind": "Pod",
        "metadata": {"name": f"{deploy}-{hash_plantilla}-x", "namespace": espacio, "labels": {"pod-template-hash": hash_plantilla},
                     "ownerReferences": [{"kind": "ReplicaSet", "name": f"{deploy}-{hash_plantilla}"}]},
        "status": estado,
    }


def interpretar(*elementos, **opciones):
    return {s["nombre"]: s for s in cluster.interpretar({"items": list(elementos)}, **opciones)}


def test_un_deployment_sano_con_sus_pods():
    servicios = interpretar(deployment("web"), pod("web", reinicios=1), pod("web", reinicios=2))
    web = servicios["tienda/deployment/web"]
    assert web["origen"] == "kubernetes" and web["estado"] == "activo"
    assert web["descripcion"] == "Deployment · nginx:1.27"
    assert web["detalle"] == {"listas": 2, "deseadas": 2, "reinicios": 3, "imagen": "nginx:1.27"}
    assert web["_kube"] == {"espacio": "tienda", "tipo": "deployment", "nombre": "web", "replicas_previas": None}


@pytest.mark.parametrize("opciones, pods, esperado", [
    ({"deseadas": 0, "listas": 0}, [], "detenido"),
    ({"deseadas": 0, "listas": 1}, [], "deteniendo"),
    ({"listas": 1}, [], "degradado"),
    ({"listas": 1}, [{"espera": "CrashLoopBackOff"}], "degradado"),
    ({"listas": 0}, [{"espera": "CrashLoopBackOff", "reinicios": 7}], "fallido"),
    ({"listas": 0}, [{"espera": "ImagePullBackOff"}], "fallido"),
    ({"listas": 0}, [{"sin_nodo": True}], "fallido"),
    ({"listas": 0}, [{"espera": "ContainerCreating"}], "iniciando"),
    ({"listas": 0}, [{"terminado": 1, "reinicios": 1}], "fallido"),
    # Entre reinicio y reinicio parece sano: con varios fallos recientes cuenta como degradado
    ({"deseadas": 1, "listas": 1}, [{"reinicios": 4, "hace_min": 1}], "degradado"),
    ({"deseadas": 1, "listas": 1}, [{"reinicios": 4, "hace_min": 30}], "activo"),
    ({"deseadas": 1, "listas": 1}, [{"reinicios": 1, "hace_min": 1}], "activo"),
    ({"listas": 1, "actualizadas": 1}, [], "recargando"),
    ({"listas": 2, "generacion": 2, "observada": 1}, [], "recargando"),
    ({"listas": 1, "atascado": True}, [], "degradado"),
    ({"listas": 0, "atascado": True}, [], "fallido"),
])
def test_estado_segun_replicas_y_pods(opciones, pods, esperado):
    servicios = interpretar(deployment("web", **opciones), *[pod("web", **p) for p in pods])
    assert servicios["tienda/deployment/web"]["estado"] == esperado


def test_motivo_del_fallo_en_el_detalle():
    servicios = interpretar(deployment("api", listas=0), pod("api", espera="CrashLoopBackOff", reinicios=5, ultimo="OOMKilled"))
    detalle = servicios["tienda/deployment/api"]["detalle"]
    assert detalle["motivo"] == "CrashLoopBackOff" and detalle["reinicios"] == 5


def test_statefulsets_daemonsets_y_espacios_del_sistema():
    sts = {"kind": "StatefulSet", "metadata": {"name": "db", "namespace": "datos"},
           "spec": {"replicas": 3, "template": {"spec": {"containers": [{"image": "postgres:16"}]}}},
           "status": {"readyReplicas": 2, "updatedReplicas": 3}}
    ds = {"kind": "DaemonSet", "metadata": {"name": "logs", "namespace": "kube-system"},
          "spec": {"template": {"spec": {"containers": [{"image": "fluent-bit"}]}}},
          "status": {"desiredNumberScheduled": 2, "numberReady": 2, "updatedNumberScheduled": 2}}
    pod_sts = {"kind": "Pod", "metadata": {"name": "db-0", "namespace": "datos", "ownerReferences": [{"kind": "StatefulSet", "name": "db"}]},
               "status": {"containerStatuses": [{"restartCount": 4, "state": {"running": {}}}]}}
    suelto = {"kind": "Pod", "metadata": {"name": "suelto", "namespace": "datos"}, "status": {}}

    servicios = interpretar(sts, ds, pod_sts, suelto)
    assert list(servicios) == ["datos/statefulset/db"]  # kube-system excluido; los pods sueltos no cuentan
    assert servicios["datos/statefulset/db"]["estado"] == "degradado"
    assert servicios["datos/statefulset/db"]["detalle"]["reinicios"] == 4
    con_sistema = interpretar(sts, ds, incluir_sistema=True)
    assert con_sistema["kube-system/daemonset/logs"]["estado"] == "activo"


def test_replicas_guardadas_al_parar():
    servicios = interpretar(deployment("web", deseadas=0, listas=0, anotaciones={cluster.ANOTACION_REPLICAS: "3"}))
    assert servicios["tienda/deployment/web"]["_kube"]["replicas_previas"] == "3"


def test_sin_permisos_mensaje_claro(monkeypatch):
    def ejecutar(*_, **__):
        raise ServiciosNoDisponibles('deployments.apps is forbidden: User "system:serviceaccount:smi:agente" cannot list')
    monkeypatch.setattr(cluster, "ejecutar", ejecutar)
    with pytest.raises(ServiciosNoDisponibles, match="smi-agente-rbac.yaml"):
        cluster.leer()


def test_contexto_del_kubeconfig(monkeypatch):
    comandos = []
    monkeypatch.setattr(cluster, "ejecutar", lambda comando, **_: comandos.append(comando) or '{"items": []}')
    assert cluster.leer(contexto="k3d-smi") == []
    assert comandos[0][:3] == ["kubectl", "--context", "k3d-smi"]
