"""
Pruebas de aislamiento multi-tenant: un usuario de la Empresa A nunca debe poder
leer ni modificar recursos de la Empresa B, aunque conozca sus identificadores.
Todas las pruebas atacan la API real (TestClient + BD SQLite en memoria).
"""
import pytest


@pytest.fixture
def escenario(api):
    """Dos empresas, cada una con su admin y un servidor."""
    token_a = api.crear_empresa("Empresa A", "admin@a.com")
    token_b = api.crear_empresa("Empresa B", "admin@b.com")
    srv_a = api.crear_servidor(token_a, "SRV-A")
    srv_b = api.crear_servidor(token_b, "SRV-B")
    return {"token_a": token_a, "token_b": token_b, "srv_a": srv_a, "srv_b": srv_b}


def test_historial_de_metricas_de_otra_empresa_devuelve_404(api, escenario):
    """Regresión del IDOR: antes bastaba con estar autenticado para leer cualquier servidor."""
    api.enviar_metrica(escenario["srv_b"]["token_auth"])

    r = api.client.get(f"/api/metricas/{escenario['srv_b']['id']}", headers=api.auth(escenario["token_a"]))
    assert r.status_code == 404

    # El dueño legítimo sí puede leerlo
    r = api.client.get(f"/api/metricas/{escenario['srv_b']['id']}", headers=api.auth(escenario["token_b"]))
    assert r.status_code == 200
    assert len(r.json()) == 1


@pytest.mark.parametrize("ruta", ["/api/metricas/", "/api/metricas/serie", "/api/metricas/ultimas"])
def test_metricas_filtradas_por_servidor_ajeno_devuelven_404(api, escenario, ruta):
    # 404 (y no 403) para no revelar siquiera que el servidor existe en otra empresa
    r = api.client.get(ruta, params={"servidor_id": escenario["srv_b"]["id"]}, headers=api.auth(escenario["token_a"]))
    assert r.status_code == 404


def test_metricas_globales_no_incluyen_otras_empresas(api, escenario):
    api.enviar_metrica(escenario["srv_a"]["token_auth"])
    api.enviar_metrica(escenario["srv_b"]["token_auth"])

    r = api.client.get("/api/metricas/", params={"rango": "1h"}, headers=api.auth(escenario["token_a"]))
    assert r.status_code == 200
    servidores = {m["servidor_id"] for m in r.json()}
    assert escenario["srv_b"]["id"] not in servidores


def test_listado_de_servidores_solo_muestra_los_propios(api, escenario):
    r = api.client.get("/api/servidores/", headers=api.auth(escenario["token_a"]))
    assert r.status_code == 200
    ids = [s["id"] for s in r.json()]
    assert ids == [escenario["srv_a"]["id"]]


@pytest.mark.parametrize("metodo, ruta, cuerpo", [
    ("patch", "/api/servidores/{id}/umbrales", {"umbral_cpu": 1, "umbral_ram": 1, "umbral_disco": 1, "umbral_red": 1}),
    ("put", "/api/servidores/{id}", {"nombre": "hackeado"}),
    ("put", "/api/servidores/{id}/asignar-usuarios", {"usuario_ids": []}),
    ("delete", "/api/servidores/{id}", None),
    ("get", "/api/servidores/{id}/reporte-pdf", None),
])
def test_no_se_pueden_modificar_servidores_de_otra_empresa(api, escenario, metodo, ruta, cuerpo):
    url = ruta.format(id=escenario["srv_b"]["id"])
    kwargs = {"headers": api.auth(escenario["token_a"])}
    if cuerpo is not None:
        kwargs["json"] = cuerpo
    r = getattr(api.client, metodo)(url, **kwargs)
    assert r.status_code == 404

    # El servidor de B sigue intacto
    r = api.client.get("/api/servidores/", headers=api.auth(escenario["token_b"]))
    assert r.json()[0]["nombre"] == "SRV-B"


def test_alertas_de_otra_empresa_no_son_visibles_ni_modificables(api, escenario):
    api.enviar_sostenida(escenario["srv_b"]["token_auth"], cpu_usage_pct=99.0)

    alertas_b = api.client.get("/api/alertas/pendientes", headers=api.auth(escenario["token_b"])).json()
    assert len(alertas_b) == 1

    alertas_a = api.client.get("/api/alertas/pendientes", headers=api.auth(escenario["token_a"])).json()
    assert alertas_a == []

    for accion in ("marcar-leida", "resolver", "reconocer"):
        r = api.client.patch(f"/api/alertas/{alertas_b[0]['id']}/{accion}", headers=api.auth(escenario["token_a"]))
        assert r.status_code == 403


def test_no_se_pueden_eliminar_empleados_de_otra_empresa(api, escenario):
    empleado_b, _ = api.crear_empleado(escenario["token_b"], "tecnico@b.com")

    r = api.client.delete(f"/api/usuarios/empleados/{empleado_b}", headers=api.auth(escenario["token_a"]))
    assert r.status_code == 404

    empleados_b = api.client.get("/api/usuarios/empleados", headers=api.auth(escenario["token_b"])).json()
    assert empleado_b in [e["id"] for e in empleados_b]


def test_no_se_pueden_asignar_usuarios_de_otra_empresa(api, escenario):
    empleado_b, token_empleado_b = api.crear_empleado(escenario["token_b"], "tecnico@b.com")

    r = api.client.put(
        f"/api/servidores/{escenario['srv_a']['id']}/asignar-usuarios",
        json={"usuario_ids": [empleado_b]},
        headers=api.auth(escenario["token_a"]),
    )
    assert r.status_code == 200
    # El empleado de B se ignora: no gana acceso al servidor de A
    servidores = api.client.get("/api/servidores/", headers=api.auth(token_empleado_b)).json()
    assert servidores == []


def test_el_informe_general_solo_incluye_los_servidores_de_la_empresa(api, escenario):
    import io
    from pypdf import PdfReader

    r = api.client.get("/api/servidores/reporte-pdf", headers=api.auth(escenario["token_a"]))
    assert r.status_code == 200
    contenido = "".join(pagina.extract_text() for pagina in PdfReader(io.BytesIO(r.content)).pages)
    assert "SRV-A" in contenido and "SRV-B" not in contenido
