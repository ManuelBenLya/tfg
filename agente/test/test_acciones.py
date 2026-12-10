"""Acciones remotas en el agente: qué se anuncia, qué comandos se ejecutan y cómo se atienden las órdenes."""
import time

import pytest

import agente as modulo
from smi_agente import acciones
from smi_agente.comun import ServiciosNoDisponibles

ID = "a" * 64
TODAS = ["reiniciar", "parar", "arrancar"]


def kube(tipo="deployment", espacio="tienda", nombre="web", previas=None, deseadas=2):
    return {"origen": "kubernetes", "nombre": f"{espacio}/{tipo}/{nombre}", "detalle": {"deseadas": deseadas},
            "_kube": {"espacio": espacio, "tipo": tipo, "nombre": nombre, "replicas_previas": previas}}


@pytest.mark.parametrize("servicio, esperado", [
    ({"origen": "sistema", "nombre": "nginx"}, TODAS),
    ({"origen": "sistema", "nombre": "sshd"}, []),
    ({"origen": "sistema", "nombre": "systemd-journald"}, []),
    ({"origen": "sistema", "nombre": "getty@tty1"}, []),
    ({"origen": "sistema", "nombre": "docker"}, []),
    ({"origen": "sistema", "nombre": "smi-agente"}, []),
    ({"origen": "sistema", "nombre": "-r"}, []),
    ({"origen": "docker", "nombre": "tienda/web", "_ids": [ID]}, TODAS),
    ({"origen": "docker", "nombre": "raro", "_ids": ["--rm"]}, []),
    (kube(), TODAS),
    (kube("daemonset"), ["reiniciar"]),
    (kube(espacio="kube-system"), []),
    (kube(nombre="--todo"), []),
    ({"origen": "http", "nombre": "web"}, []),
])
def test_acciones_anunciadas(servicio, esperado, monkeypatch):
    monkeypatch.setattr(acciones, "ES_WINDOWS", False)
    assert acciones.anunciables(servicio) == esperado


def test_ni_el_propio_agente_ni_windows(monkeypatch):
    monkeypatch.setattr(acciones, "ES_WINDOWS", False)
    assert acciones.anunciables({"origen": "sistema", "nombre": "monitor"}, unidad_agente="monitor") == []
    monkeypatch.setattr(acciones, "ES_WINDOWS", True)
    assert acciones.anunciables({"origen": "sistema", "nombre": "Spooler"}) == []


@pytest.fixture
def comandos(monkeypatch):
    lista = []
    monkeypatch.setattr(acciones, "ejecutar", lambda comando, **_: lista.append(comando) or "")
    return lista


def test_comandos_de_sistema_y_docker(comandos):
    assert "correcto" in acciones.ejecutar_accion({"origen": "sistema", "nombre": "nginx"}, "reiniciar")
    acciones.ejecutar_accion({"origen": "docker", "nombre": "tienda/web", "_ids": [ID, "b" * 64]}, "parar")
    assert comandos == [
        ["systemctl", "restart", "--no-ask-password", "--", "nginx.service"],
        ["docker", "stop", "--", ID, "b" * 64],
    ]


def test_comandos_de_kubernetes(comandos):
    assert "rollout" in acciones.ejecutar_accion(kube(), "reiniciar", kube_contexto="k3d-smi")
    assert acciones.ejecutar_accion(kube(deseadas=3), "parar") == "escalado a 0 réplicas (tenía 3)"
    assert acciones.ejecutar_accion(kube(deseadas=0, previas="3"), "arrancar") == "escalado a 3 réplicas"
    assert comandos == [
        ["kubectl", "--context", "k3d-smi", "-n", "tienda", "rollout", "restart", "deployment/web"],
        ["kubectl", "-n", "tienda", "annotate", "deployment/web", f"{acciones.ANOTACION_REPLICAS}=3", "--overwrite"],
        ["kubectl", "-n", "tienda", "scale", "deployment/web", "--replicas=0"],
        ["kubectl", "-n", "tienda", "scale", "deployment/web", "--replicas=3"],
        ["kubectl", "-n", "tienda", "annotate", "deployment/web", f"{acciones.ANOTACION_REPLICAS}-"],
    ]
    comandos.clear()
    # Sin nada que hacer no se ejecuta ningún comando; sin anotación se arranca con 1 réplica
    assert "ya estaba parado" in acciones.ejecutar_accion(kube(deseadas=0), "parar")
    assert "ya estaba en marcha" in acciones.ejecutar_accion(kube(deseadas=2), "arrancar")
    assert comandos == []
    assert acciones.ejecutar_accion(kube(deseadas=0, previas="no-es-un-numero"), "arrancar") == "escalado a 1 réplica"


def test_errores_con_mensaje_claro(monkeypatch):
    def falla(*_, **__):
        raise ServiciosNoDisponibles("Failed to restart nginx.service: Interactive authentication required.")
    monkeypatch.setattr(acciones, "ejecutar", falla)
    with pytest.raises(acciones.AccionFallida, match="root"):
        acciones.ejecutar_accion({"origen": "sistema", "nombre": "nginx"}, "reiniciar")
    with pytest.raises(acciones.AccionFallida, match="origen http"):
        acciones.ejecutar_accion({"origen": "http", "nombre": "web"}, "reiniciar")


# -------------------------------------------------------------------
# Órdenes en el agente
# -------------------------------------------------------------------

class Respuesta:
    def __init__(self, datos, codigo=200):
        self.status_code, self._datos = codigo, datos

    def json(self):
        return self._datos


@pytest.fixture
def agente(monkeypatch):
    mensajes, enviados = [], []
    instancia = modulo.Agente("http://backend/api/metricas/", "token", registrar=mensajes.append, permitir_acciones=True)
    instancia.mensajes, instancia.enviados = mensajes, enviados

    def post(url, cuerpo, token, sesion=None):
        enviados.append((url, cuerpo))
        return Respuesta({"status": "ok", "alertas": 0, "comprobaciones": []})

    monkeypatch.setattr(instancia, "_post", post)
    monkeypatch.setattr(modulo.acciones, "ES_WINDOWS", False)
    monkeypatch.setattr(modulo.sistema, "leer", lambda: [
        {"origen": "sistema", "nombre": "nginx", "estado": "activo"},
        {"origen": "sistema", "nombre": "sshd", "estado": "activo"},
    ])
    monkeypatch.setattr(modulo.contenedores, "leer", lambda: [])
    return instancia


def informar(agente):
    agente._proximo_informe_servicios = 0
    agente.informar_servicios()
    return agente.enviados[-1][1]


def test_solo_se_anuncian_acciones_si_estan_permitidas(agente):
    cuerpo = informar(agente)
    nginx, sshd = cuerpo["servicios"]
    assert nginx["acciones"] == TODAS and "acciones" not in sshd
    agente.permitir_acciones = False
    assert all("acciones" not in s for s in informar(agente)["servicios"])


@pytest.mark.parametrize("permitir, orden, esperado", [
    (False, {"origen": "sistema", "nombre": "nginx", "accion": "reiniciar"}, "desactivadas"),
    (True, {"origen": "sistema", "nombre": "apache", "accion": "reiniciar"}, "no aparece"),
    (True, {"origen": "sistema", "nombre": "sshd", "accion": "parar"}, "no permite"),
])
def test_ordenes_rechazadas(agente, permitir, orden, esperado):
    informar(agente)
    agente.permitir_acciones = permitir
    agente.ejecutar_orden({"id": 7, **orden})
    url, cuerpo = agente.enviados[-1]
    assert url == "http://backend/api/servicios/acciones/7/resultado"
    assert cuerpo["estado"] == "fallida" and esperado in cuerpo["resultado"]


def test_orden_ejecutada_en_segundo_plano(agente, monkeypatch):
    informar(agente)
    ejecutadas = []
    monkeypatch.setattr(modulo.acciones, "ejecutar_accion",
                        lambda servicio, accion, contexto: ejecutadas.append((servicio["nombre"], accion)) or "correcto")
    orden = {"id": 9, "origen": "sistema", "nombre": "nginx", "accion": "reiniciar"}
    respuesta = Respuesta({"status": "ok", "ordenes": [orden, orden, "basura", {"id": "x"}]}, 201)
    agente._recibir_ordenes(respuesta)
    agente._recibir_ordenes(respuesta)  # La misma orden repetida no se ejecuta dos veces

    limite = time.monotonic() + 5
    while not any(url.endswith("/acciones/9/resultado") for url, _ in agente.enviados) and time.monotonic() < limite:
        time.sleep(0.05)
    resultados = [cuerpo for url, cuerpo in agente.enviados if url.endswith("/resultado")]
    assert resultados == [{"estado": "completada", "resultado": "correcto"}]
    assert ejecutadas == [("nginx", "reiniciar")]
    assert agente._proximo_informe_servicios == 0  # el estado nuevo se envía en el próximo ciclo
