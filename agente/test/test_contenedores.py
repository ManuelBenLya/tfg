"""Interpretación de docker inspect: estados, agrupación por Compose y errores de Docker."""
import pytest

from smi_agente import contenedores
from smi_agente.comun import FuenteParada, ServiciosNoDisponibles


def contenedor(nombre, estado="running", codigo=0, salud=None, proyecto=None, servicio=None, reinicios=0,
               imagen="nginx:1.27", politica="unless-stopped", puntual=False, oom=False):
    etiquetas = {}
    if proyecto:
        etiquetas = {"com.docker.compose.project": proyecto, "com.docker.compose.service": servicio}
        if puntual:
            etiquetas["com.docker.compose.oneoff"] = "True"
    state = {"Status": estado, "ExitCode": codigo, "OOMKilled": oom}
    if salud:
        state["Health"] = {"Status": salud}
    return {
        "Id": f"id-{nombre}", "Name": f"/{nombre}", "RestartCount": reinicios, "State": state,
        "Config": {"Image": imagen, "Labels": etiquetas}, "HostConfig": {"RestartPolicy": {"Name": politica}},
    }


def por_nombre(lista):
    return {s["nombre"]: s for s in contenedores.interpretar(lista)}


@pytest.mark.parametrize("estado, codigo, salud, esperado", [
    ("running", 0, None, "activo"),
    ("running", 0, "healthy", "activo"),
    ("running", 0, "unhealthy", "degradado"),
    ("running", 0, "starting", "iniciando"),
    ("restarting", 1, None, "iniciando"),
    ("paused", 0, None, "pausado"),
    ("exited", 0, None, "detenido"),
    ("created", 0, None, "detenido"),
    ("exited", 137, None, "fallido"),
    ("dead", 0, None, "fallido"),
])
def test_estado_de_un_contenedor(estado, codigo, salud, esperado):
    servicio = contenedores.interpretar([contenedor("app", estado, codigo, salud)])[0]
    assert servicio["estado"] == esperado
    assert servicio["origen"] == "docker" and servicio["nombre"] == "app"


def test_las_replicas_de_compose_son_un_solo_servicio():
    servicios = por_nombre([
        contenedor("tienda-web-1", proyecto="tienda", servicio="web", reinicios=2),
        contenedor("tienda-web-2", proyecto="tienda", servicio="web", reinicios=1),
        contenedor("tienda-db-1", proyecto="tienda", servicio="db", imagen="postgres:16", salud="healthy"),
        contenedor("tienda-run-1", "exited", 1, proyecto="tienda", servicio="migrar", puntual=True),
        contenedor("suelto", politica="no"),
    ])
    assert sorted(servicios) == ["suelto", "tienda/db", "tienda/web"]  # el contenedor de "compose run" no cuenta
    web = servicios["tienda/web"]
    assert web["estado"] == "activo"
    assert web["descripcion"] == "Compose «tienda» · nginx:1.27"
    assert web["detalle"] == {"imagen": "nginx:1.27", "en_marcha": 2, "total": 2, "reinicios": 3}
    assert web["arranque"] == "automatico"
    assert sorted(web["_ids"]) == ["id-tienda-web-1", "id-tienda-web-2"]
    assert servicios["tienda/db"]["detalle"]["salud"] == "healthy"
    assert servicios["suelto"]["arranque"] == "manual"


@pytest.mark.parametrize("estados, esperado", [
    ([("running", 0), ("exited", 1)], "degradado"),
    ([("running", 0), ("exited", 0)], "degradado"),
    ([("exited", 1), ("exited", 0)], "fallido"),
    ([("exited", 0), ("created", 0)], "detenido"),
    ([("running", 0), ("restarting", 1)], "iniciando"),
])
def test_estado_de_un_servicio_con_varias_replicas(estados, esperado):
    lista = [contenedor(f"p-web-{i}", e, c, proyecto="p", servicio="web") for i, (e, c) in enumerate(estados)]
    assert contenedores.interpretar(lista)[0]["estado"] == esperado


def test_un_contenedor_caido_indica_el_codigo_y_si_fue_por_memoria():
    servicio = contenedores.interpretar([contenedor("worker", "exited", 137, oom=True)])[0]
    assert servicio["estado"] == "fallido"
    assert servicio["detalle"]["codigo_salida"] == 137
    assert servicio["detalle"]["motivo"] == "sin memoria (OOMKilled)"


def test_errores_de_docker_con_mensaje_claro(monkeypatch):
    def falla(mensaje):
        def ejecutar(*_, **__):
            raise ServiciosNoDisponibles(mensaje)
        return ejecutar

    monkeypatch.setattr(contenedores, "ejecutar", falla("permission denied while trying to connect to the Docker daemon socket"))
    with pytest.raises(ServiciosNoDisponibles, match="grupo «docker»"):
        contenedores.leer()

    monkeypatch.setattr(contenedores, "ejecutar", falla("Cannot connect to the Docker daemon at unix:///var/run/docker.sock."))
    with pytest.raises(FuenteParada):
        contenedores.leer()


def test_sin_contenedores_no_llama_a_inspect(monkeypatch):
    llamadas = []
    monkeypatch.setattr(contenedores, "ejecutar", lambda comando, **_: llamadas.append(comando) or "")
    assert contenedores.leer() == []
    assert len(llamadas) == 1 and llamadas[0][:2] == ["docker", "ps"]


def test_un_contenedor_parado_no_arrastra_el_ultimo_healthcheck():
    servicio = contenedores.interpretar([contenedor("web", "exited", 0, salud="unhealthy")])[0]
    assert servicio["estado"] == "detenido" and "salud" not in servicio["detalle"]


def test_errores_sin_las_lineas_de_ayuda():
    from smi_agente.comun import resumen_error
    texto = ("Failed to start man-db.service: Access denied as the requested operation requires interactive authentication.\n"
             "See system logs and 'systemctl status man-db.service' for details.\n")
    assert resumen_error(texto).startswith("Failed to start man-db.service: Access denied")
    assert "See system logs" not in resumen_error(texto)
    assert resumen_error("See system logs") == "See system logs"
