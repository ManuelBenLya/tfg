"""
Exposición de datos y validación de entradas.
"""
import uuid

import pytest


def test_listado_de_servidores_no_expone_token_ni_webhooks(api):
    token_admin = api.crear_empresa("Empresa A", "admin@a.com")
    r = api.client.put(
        "/api/usuarios/ajustes",
        json={"discord_webhook": "https://discord.com/api/webhooks/123/secreto"},
        headers=api.auth(token_admin),
    )
    assert r.status_code == 200
    srv = api.crear_servidor(token_admin)
    _, token_tecnico = api.crear_empleado(token_admin, "tecnico@a.com")
    api.client.put(
        f"/api/servidores/{srv['id']}/asignar-usuarios",
        json={"usuario_ids": [api.client.get("/api/usuarios/me", headers=api.auth(token_admin)).json()["id"],
                              api.client.get("/api/usuarios/me", headers=api.auth(token_tecnico)).json()["id"]]},
        headers=api.auth(token_admin),
    )

    # El técnico lista los servidores: no debe ver ni el hash del token ni el webhook del admin
    r = api.client.get("/api/servidores/", headers=api.auth(token_tecnico))
    assert r.status_code == 200
    cuerpo = r.text
    assert "token_auth" not in cuerpo
    assert "secreto" not in cuerpo
    assert "discord_webhook" not in cuerpo
    usuarios = r.json()[0]["usuarios_con_acceso"]
    assert {u["email"] for u in usuarios} == {"admin@a.com", "tecnico@a.com"}
    assert set(usuarios[0].keys()) == {"id", "email", "rol"}


def test_listado_de_empleados_no_expone_webhooks(api):
    token_admin = api.crear_empresa("Empresa A", "admin@a.com")
    api.client.put(
        "/api/usuarios/ajustes",
        json={"slack_webhook": "https://hooks.slack.com/services/secreto"},
        headers=api.auth(token_admin),
    )
    r = api.client.get("/api/usuarios/empleados", headers=api.auth(token_admin))
    assert r.status_code == 200
    assert "secreto" not in r.text


def test_el_token_solo_se_devuelve_al_crear_el_servidor(api):
    token_admin = api.crear_empresa("Empresa A", "admin@a.com")
    creado = api.crear_servidor(token_admin)
    assert "token_auth" in creado

    listado = api.client.get("/api/servidores/", headers=api.auth(token_admin)).json()
    assert "token_auth" not in listado[0]


@pytest.mark.parametrize("campo, url", [
    ("discord_webhook", "http://169.254.169.254/latest/meta-data/"),
    ("discord_webhook", "http://db:5432/"),
    ("discord_webhook", "https://discord.com.atacante.net/api/webhooks/1/x"),
    ("slack_webhook", "https://example.com/hooks.slack.com/"),
    ("slack_webhook", "http://hooks.slack.com/services/x"),
])
def test_webhooks_con_dominio_no_permitido_se_rechazan(api, campo, url):
    """Protección SSRF: solo se aceptan los dominios oficiales de Discord y Slack."""
    token_admin = api.crear_empresa("Empresa A", "admin@a.com")
    r = api.client.put("/api/usuarios/ajustes", json={campo: url}, headers=api.auth(token_admin))
    assert r.status_code == 422


def test_webhooks_validos_y_vaciado(api):
    token_admin = api.crear_empresa("Empresa A", "admin@a.com")
    validos = {
        "discord_webhook": "https://discord.com/api/webhooks/123/abc",
        "slack_webhook": "https://hooks.slack.com/services/T0/B0/xyz",
    }
    assert api.client.put("/api/usuarios/ajustes", json=validos, headers=api.auth(token_admin)).status_code == 200
    me = api.client.get("/api/usuarios/me", headers=api.auth(token_admin)).json()
    assert me["discord_webhook"] == validos["discord_webhook"]

    # Una cadena vacía elimina el webhook
    vacio = {"discord_webhook": "", "slack_webhook": "  "}
    assert api.client.put("/api/usuarios/ajustes", json=vacio, headers=api.auth(token_admin)).status_code == 200
    me = api.client.get("/api/usuarios/me", headers=api.auth(token_admin)).json()
    assert me["discord_webhook"] is None and me["slack_webhook"] is None


@pytest.mark.parametrize("cuerpo", [
    {"email": "tecnico@a.com", "password": "Password123!", "rol": "superadmin"},
    {"email": "tecnico@a.com", "password": "Password123!", "rol": "root"},
    {"email": "no-es-un-email", "password": "Password123!", "rol": "usuario"},
    {"email": "tecnico@a.com", "password": "corta", "rol": "usuario"},
])
def test_alta_de_empleado_valida_rol_email_y_password(api, cuerpo):
    token_admin = api.crear_empresa("Empresa A", "admin@a.com")
    r = api.client.post("/api/usuarios/empleados", json=cuerpo, headers=api.auth(token_admin))
    assert r.status_code == 422


def test_clave_maestra_incorrecta_o_ausente(client):
    datos = {"nombre_empresa": "X", "email": "x@x.com", "password": "Password123!"}
    assert client.post("/api/usuarios/crear-empresa-master", json=datos,
                       headers={"x-master-key": "clave-maestra-tfg-2026-secure"}).status_code == 403
    assert client.post("/api/usuarios/crear-empresa-master", json=datos).status_code == 422
    assert client.delete(f"/api/usuarios/empresa-master/{uuid.uuid4()}",
                         headers={"x-master-key": "incorrecta"}).status_code == 403


def test_historial_con_uuid_invalido_devuelve_422_y_no_500(api):
    token_admin = api.crear_empresa("Empresa A", "admin@a.com")
    r = api.client.get("/api/metricas/no-es-un-uuid", headers=api.auth(token_admin))
    assert r.status_code == 422
