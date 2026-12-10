"""Informe de servicios del agente: fuentes, orígenes y respuesta del backend."""
import pytest

import agente as modulo
from smi_agente.comun import FuenteParada, NoInstalado, ServiciosNoDisponibles


class Respuesta:
    def __init__(self, datos, codigo=200):
        self.status_code = codigo
        self._datos = datos

    def json(self):
        return self._datos


@pytest.fixture
def agente(monkeypatch):
    mensajes = []
    instancia = modulo.Agente("http://backend/api/metricas/", "token", registrar=mensajes.append)
    instancia.mensajes = mensajes
    instancia.enviados = []
    instancia.respuesta = {"status": "ok", "alertas": 0, "comprobaciones": []}

    def post(url, cuerpo, token):
        instancia.enviados.append((url, cuerpo))
        return Respuesta(instancia.respuesta)

    monkeypatch.setattr(instancia, "_post", post)
    monkeypatch.setattr(modulo.sistema, "leer", lambda: [{"origen": "sistema", "nombre": "cron", "estado": "activo"}])
    monkeypatch.setattr(modulo.contenedores, "leer", lambda: [
        {"origen": "docker", "nombre": "tienda/web", "estado": "activo", "_ids": ["abc"]}])
    return instancia


def informar(agente):
    agente._proximo_informe_servicios = 0
    agente.informar_servicios()
    return agente.enviados[-1][1]


def test_hasta_confirmar_el_backend_solo_envia_el_sistema(agente):
    agente.respuesta = {"status": "ok", "alertas": 0}  # backend 1.2: sin "comprobaciones"
    cuerpo = informar(agente)
    assert agente.enviados[-1][0] == "http://backend/api/servicios/"
    assert cuerpo == {"servicios": [{"origen": "sistema", "nombre": "cron", "estado": "activo"}], "origenes": ["sistema"]}
    assert informar(agente)["origenes"] == ["sistema"]  # sigue siendo un backend antiguo


def test_con_un_backend_nuevo_envia_docker_sin_los_datos_internos(agente):
    informar(agente)
    assert agente._proximo_informe_servicios == 0  # confirmado: el siguiente informe va sin esperar
    cuerpo = informar(agente)
    assert cuerpo["origenes"] == ["sistema", "docker"]
    assert {"origen": "docker", "nombre": "tienda/web", "estado": "activo"} in cuerpo["servicios"]
    assert agente.servicios_actuales[("docker", "tienda/web")]["_ids"] == ["abc"]
    assert any("2 enviados (sistema 1, docker 1)" in m for m in agente.mensajes)


def test_las_comprobaciones_recibidas_se_ejecutan_en_el_siguiente_informe(agente, monkeypatch):
    agente.respuesta = {"status": "ok", "alertas": 0, "comprobaciones": [
        {"nombre": "web", "url": "http://localhost:8080/salud", "codigo_esperado": None, "latencia_max_ms": None}]}
    informar(agente)
    assert len(agente.comprobaciones) == 1
    monkeypatch.setattr(modulo.comprobaciones, "ejecutar_todas",
                        lambda lista: [{"origen": "http", "nombre": c["nombre"], "estado": "activo"} for c in lista])
    cuerpo = informar(agente)
    assert cuerpo["origenes"] == ["sistema", "docker", "http"]
    assert {"origen": "http", "nombre": "web", "estado": "activo"} in cuerpo["servicios"]


def test_cada_fuente_falla_por_separado(agente, monkeypatch):
    informar(agente)  # backend nuevo confirmado

    def falla(error):
        def leer():
            raise error
        return leer

    # Docker parado: se informa como leído y vacío
    monkeypatch.setattr(modulo.contenedores, "leer", falla(FuenteParada("el servicio de Docker no está en marcha")))
    cuerpo = informar(agente)
    assert cuerpo["origenes"] == ["sistema", "docker"]
    assert [s["origen"] for s in cuerpo["servicios"]] == ["sistema"]
    assert any("docker: el servicio de Docker no está en marcha" in m for m in agente.mensajes)

    # Sin permisos: el origen no se incluye (los vigilados conservan su estado) y se avisa una sola vez
    monkeypatch.setattr(modulo.contenedores, "leer", falla(ServiciosNoDisponibles("sin permiso para usar Docker")))
    assert informar(agente)["origenes"] == ["sistema"]
    informar(agente)
    assert sum("sin permiso" in m for m in agente.mensajes) == 1

    # Docker no instalado: sin avisos y sin volver a probar en una hora
    llamadas = []
    def no_instalado():
        llamadas.append(1)
        raise NoInstalado("docker no está instalado")
    monkeypatch.setattr(modulo.contenedores, "leer", no_instalado)
    informar(agente)
    informar(agente)
    assert llamadas == [1]
    assert not any("docker no está instalado" in m for m in agente.mensajes)


def test_sin_docker_no_se_leen_contenedores(agente):
    agente.docker = False
    informar(agente)
    assert informar(agente)["origenes"] == ["sistema"]


def test_kubernetes_solo_si_se_activa(agente, monkeypatch):
    llamadas = []
    monkeypatch.setattr(modulo.cluster, "leer", lambda contexto, sistema: llamadas.append((contexto, sistema)) or [
        {"origen": "kubernetes", "nombre": "tienda/deployment/web", "estado": "activo", "_kube": {}}])
    informar(agente)
    assert "kubernetes" not in informar(agente)["origenes"]
    agente.kubernetes, agente.kube_contexto = True, "k3d-smi"
    cuerpo = informar(agente)
    assert cuerpo["origenes"] == ["sistema", "docker", "kubernetes"]
    assert llamadas == [("k3d-smi", False)]
    assert {"origen": "kubernetes", "nombre": "tienda/deployment/web", "estado": "activo"} in cuerpo["servicios"]
