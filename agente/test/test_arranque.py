"""Opciones de arranque: valen igual con la bandeja que sin interfaz."""
import pytest

import agente as modulo

VARIABLES = ("SMI_SIN_SERVICIOS", "SMI_SIN_DOCKER", "SMI_KUBERNETES", "SMI_KUBE_CONTEXTO", "SMI_PERMITIR_ACCIONES")


@pytest.fixture(autouse=True)
def sin_variables(monkeypatch):
    for variable in VARIABLES:
        monkeypatch.delenv(variable, raising=False)


def opciones(*argumentos):
    return modulo.opciones_de_arranque(modulo.crear_parser().parse_args(list(argumentos)))


def test_por_defecto_todo_desactivado():
    assert opciones() == {
        "sin_servicios": False, "sin_docker": False, "kubernetes": False,
        "kube_contexto": None, "kube_sistema": False, "permitir_acciones": False,
    }


def test_argumentos():
    resultado = opciones("--permitir-acciones", "--sin-docker", "--kubernetes", "--kube-contexto", "k3d-prueba",
                         "--kube-incluir-sistema")
    assert resultado["permitir_acciones"] and resultado["sin_docker"] and resultado["kubernetes"]
    assert resultado["kube_contexto"] == "k3d-prueba" and resultado["kube_sistema"]
    assert not resultado["sin_servicios"]


@pytest.mark.parametrize("valor, activada", [("1", True), ("true", True), ("sí", True), ("SI", True),
                                             ("0", False), ("no", False), ("", False)])
def test_variables_de_entorno(monkeypatch, valor, activada):
    monkeypatch.setenv("SMI_PERMITIR_ACCIONES", valor)
    monkeypatch.setenv("SMI_SIN_SERVICIOS", valor)
    resultado = opciones()
    assert resultado["permitir_acciones"] is activada
    assert resultado["sin_servicios"] is activada


def test_contexto_desde_variable(monkeypatch):
    monkeypatch.setenv("SMI_KUBE_CONTEXTO", "produccion")
    assert opciones()["kube_contexto"] == "produccion"
    assert opciones("--kube-contexto", "otro")["kube_contexto"] == "otro"


def test_las_opciones_llegan_al_modo_con_bandeja(monkeypatch):
    """Antes, `python agente.py --permitir-acciones` abría la bandeja e ignoraba la opción sin avisar."""
    recibido = {}
    monkeypatch.setattr(modulo, "ejecutar_con_interfaz", lambda argumentos: recibido.setdefault("bandeja", argumentos) and 0)
    monkeypatch.setattr(modulo, "ejecutar_sin_interfaz", lambda argumentos: recibido.setdefault("sin", argumentos) and 0)

    modulo.main(["--permitir-acciones", "--sin-docker"])
    assert "sin" not in recibido
    assert modulo.opciones_de_arranque(recibido["bandeja"])["permitir_acciones"]
    assert modulo.opciones_de_arranque(recibido["bandeja"])["sin_docker"]


def test_sin_interfaz_sigue_yendo_al_modo_consola(monkeypatch):
    recibido = {}
    monkeypatch.setattr(modulo, "ejecutar_con_interfaz", lambda argumentos: recibido.setdefault("bandeja", argumentos) and 0)
    monkeypatch.setattr(modulo, "ejecutar_sin_interfaz", lambda argumentos: recibido.setdefault("sin", argumentos) and 0)

    modulo.main(["--sin-interfaz", "--url", "http://backend", "--token", "t"])
    assert "bandeja" not in recibido and recibido["sin"].url == "http://backend"
