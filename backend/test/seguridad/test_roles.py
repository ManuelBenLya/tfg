"""
Control de acceso basado en roles: un técnico (rol "usuario") no puede ejecutar
operaciones de administrador, y sin JWT no se accede a nada.
"""
import pytest


@pytest.fixture
def tecnico(api):
    token_admin = api.crear_empresa("Empresa A", "admin@a.com")
    srv = api.crear_servidor(token_admin)
    _, token_tecnico = api.crear_empleado(token_admin, "tecnico@a.com", rol="usuario")
    return {"token": token_tecnico, "srv": srv, "token_admin": token_admin}


@pytest.mark.parametrize("metodo, ruta, cuerpo", [
    ("post", "/api/servidores/", {"nombre": "X", "ip_direccion": "1.1.1.1"}),
    ("get", "/api/usuarios/empleados", None),
    ("post", "/api/usuarios/empleados", {"email": "otro@a.com", "password": "Password123!", "rol": "admin"}),
    ("patch", "/api/servidores/{id}/umbrales", {"umbral_cpu": 1, "umbral_ram": 1, "umbral_disco": 1, "umbral_red": 1}),
    ("put", "/api/servidores/{id}", {"nombre": "renombrado"}),
    ("put", "/api/servidores/{id}/asignar-usuarios", {"usuario_ids": []}),
    ("delete", "/api/servidores/{id}", None),
    ("get", "/api/usuarios/empresa/smtp", None),
    ("put", "/api/usuarios/empresa/smtp", {"smtp_host": "smtp.evil.com"}),
])
def test_tecnico_no_puede_usar_endpoints_de_admin(api, tecnico, metodo, ruta, cuerpo):
    kwargs = {"headers": api.auth(tecnico["token"])}
    if cuerpo is not None:
        kwargs["json"] = cuerpo
    r = getattr(api.client, metodo)(ruta.format(id=tecnico["srv"]["id"]), **kwargs)
    assert r.status_code == 403


def test_tecnico_solo_ve_servidores_asignados(api, tecnico):
    assert api.client.get("/api/servidores/", headers=api.auth(tecnico["token"])).json() == []

    tecnico_id = api.client.get("/api/usuarios/me", headers=api.auth(tecnico["token"])).json()["id"]
    admin_id = api.client.get("/api/usuarios/me", headers=api.auth(tecnico["token_admin"])).json()["id"]
    api.client.put(
        f"/api/servidores/{tecnico['srv']['id']}/asignar-usuarios",
        json={"usuario_ids": [admin_id, tecnico_id]},
        headers=api.auth(tecnico["token_admin"]),
    )
    servidores = api.client.get("/api/servidores/", headers=api.auth(tecnico["token"])).json()
    assert [s["id"] for s in servidores] == [tecnico["srv"]["id"]]


@pytest.mark.parametrize("ruta", ["/api/servidores/", "/api/alertas/pendientes", "/api/metricas/", "/api/usuarios/me"])
def test_sin_jwt_o_con_jwt_falso_devuelve_401(client, ruta):
    assert client.get(ruta).status_code == 401
    assert client.get(ruta, headers={"Authorization": "Bearer token.falso.firma"}).status_code == 401
