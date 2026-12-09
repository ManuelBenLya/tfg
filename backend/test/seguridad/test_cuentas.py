"""
Gestión de contraseñas y sesiones: cambio de contraseña, contraseña temporal asignada por
un administrador, recuperación por correo, invalidación de sesiones y límite de intentos.
"""
import re
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.api import usuarios as api_usuarios
from conftest import MASTER_KEY

PASSWORD = "Password123!"


@pytest.fixture
def correos(monkeypatch):
    """Captura los correos que enviaría la API (sin SMTP real)."""
    enviados = []

    def falso_enviar(empresa, destinatario, asunto, cuerpo):
        enviados.append({"para": destinatario, "asunto": asunto, "cuerpo": cuerpo})
        return True

    monkeypatch.setattr(api_usuarios, "enviar_email", falso_enviar)
    return enviados


def _me(api, token):
    return api.client.get("/api/usuarios/me", headers=api.auth(token))


# -------------------------------------------------------------------
# Cambio de contraseña por el propio usuario
# -------------------------------------------------------------------
def test_cambiar_password_cierra_las_demas_sesiones(api):
    token = api.crear_empresa("Empresa Cuentas", "admin@cuentas.com")
    otra_sesion = api.login("admin@cuentas.com", PASSWORD)

    r = api.client.put(
        "/api/usuarios/me/password",
        json={"password_actual": PASSWORD, "password_nueva": "OtraClave456!"},
        headers=api.auth(token),
    )
    assert r.status_code == 200
    token_nuevo = r.json()["access_token"]

    assert _me(api, token_nuevo).status_code == 200
    assert _me(api, otra_sesion).status_code == 401
    assert _me(api, token).status_code == 401
    assert api.client.post("/api/usuarios/login", data={"username": "admin@cuentas.com", "password": PASSWORD}).status_code == 401
    api.login("admin@cuentas.com", "OtraClave456!")


@pytest.mark.parametrize("actual,nueva,codigo", [
    ("incorrecta", "OtraClave456!", 400),
    (PASSWORD, PASSWORD, 400),
    (PASSWORD, "corta", 422),
])
def test_cambio_de_password_invalido(api, actual, nueva, codigo):
    token = api.crear_empresa("Empresa Cuentas", "admin@cuentas.com")
    r = api.client.put(
        "/api/usuarios/me/password",
        json={"password_actual": actual, "password_nueva": nueva},
        headers=api.auth(token),
    )
    assert r.status_code == codigo
    assert _me(api, token).status_code == 200


# -------------------------------------------------------------------
# Contraseña temporal asignada por un administrador
# -------------------------------------------------------------------
def test_admin_restablece_la_password_de_un_empleado(api):
    admin = api.crear_empresa("Empresa Cuentas", "admin@cuentas.com")
    empleado_id, sesion_empleado = api.crear_empleado(admin, "tec@cuentas.com")

    r = api.client.put(
        f"/api/usuarios/empleados/{empleado_id}/password",
        json={"password_nueva": "Temporal789!"},
        headers=api.auth(admin),
    )
    assert r.status_code == 200
    assert _me(api, sesion_empleado).status_code == 401
    api.login("tec@cuentas.com", "Temporal789!")


def test_restablecer_password_de_empleado_requiere_admin_de_la_misma_empresa(api):
    admin = api.crear_empresa("Empresa Cuentas", "admin@cuentas.com")
    empleado_id, tecnico = api.crear_empleado(admin, "tec@cuentas.com")
    ajeno = api.crear_empresa("Empresa Ajena", "admin@ajena.com")
    ruta = f"/api/usuarios/empleados/{empleado_id}/password"
    cuerpo = {"password_nueva": "Temporal789!"}

    assert api.client.put(ruta, json=cuerpo, headers=api.auth(ajeno)).status_code == 404
    assert api.client.put(ruta, json=cuerpo, headers=api.auth(tecnico)).status_code == 403

    admin_id = _me(api, admin).json()["id"]
    r = api.client.put(f"/api/usuarios/empleados/{admin_id}/password", json=cuerpo, headers=api.auth(admin))
    assert r.status_code == 400


# -------------------------------------------------------------------
# Recuperación por correo
# -------------------------------------------------------------------
def _token_del_correo(correo) -> str:
    return re.search(r"/restablecer\?token=(\S+)", correo["cuerpo"]).group(1)


def test_recuperacion_de_password_por_correo(api, correos):
    api.crear_empresa("Empresa Cuentas", "admin@cuentas.com")

    r = api.client.post("/api/usuarios/recuperar-password", json={"email": "admin@cuentas.com"})
    assert r.status_code == 202
    assert len(correos) == 1 and correos[0]["para"] == "admin@cuentas.com"
    token = _token_del_correo(correos[0])

    r = api.client.post("/api/usuarios/restablecer-password", json={"token": token, "password_nueva": "Recuperada1!"})
    assert r.status_code == 200
    api.login("admin@cuentas.com", "Recuperada1!")

    # El enlace es de un solo uso: la contraseña ya cambió
    r = api.client.post("/api/usuarios/restablecer-password", json={"token": token, "password_nueva": "OtraMas22!"})
    assert r.status_code == 400


def test_recuperacion_no_revela_si_el_email_existe(api, correos):
    api.crear_empresa("Empresa Cuentas", "admin@cuentas.com")
    existe = api.client.post("/api/usuarios/recuperar-password", json={"email": "admin@cuentas.com"})
    no_existe = api.client.post("/api/usuarios/recuperar-password", json={"email": "nadie@cuentas.com"})

    assert existe.status_code == no_existe.status_code == 202
    assert existe.json() == no_existe.json()
    assert [c["para"] for c in correos] == ["admin@cuentas.com"]


def test_token_de_recuperacion_no_sirve_como_sesion_ni_al_reves(api, correos):
    sesion = api.crear_empresa("Empresa Cuentas", "admin@cuentas.com")
    api.client.post("/api/usuarios/recuperar-password", json={"email": "admin@cuentas.com"})
    token_reset = _token_del_correo(correos[0])

    assert _me(api, token_reset).status_code == 401
    r = api.client.post("/api/usuarios/restablecer-password", json={"token": sesion, "password_nueva": "Recuperada1!"})
    assert r.status_code == 400


def test_token_antiguo_sin_tipo_ni_huella_se_rechaza(api):
    """Los tokens emitidos antes de esta versión (solo con "sub") ya no son válidos."""
    api.crear_empresa("Empresa Cuentas", "admin@cuentas.com")
    from app.core.config import settings

    antiguo = jwt.encode(
        {"sub": "admin@cuentas.com", "exp": datetime.now(timezone.utc) + timedelta(minutes=30)},
        settings.SECRET_KEY, algorithm=settings.ALGORITHM,
    )
    assert _me(api, antiguo).status_code == 401


# -------------------------------------------------------------------
# Límite de intentos de login
# -------------------------------------------------------------------
def test_login_se_bloquea_tras_cinco_intentos_fallidos(api):
    api.crear_empresa("Empresa Cuentas", "admin@cuentas.com")
    for _ in range(5):
        r = api.client.post("/api/usuarios/login", data={"username": "admin@cuentas.com", "password": "mala"})
        assert r.status_code == 401

    # Bloqueado incluso con la contraseña correcta
    r = api.client.post("/api/usuarios/login", data={"username": "admin@cuentas.com", "password": PASSWORD})
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0


def test_el_bloqueo_es_por_cuenta(api):
    api.crear_empresa("Empresa Cuentas", "admin@cuentas.com")
    api.client.post(
        "/api/usuarios/crear-empresa-master",
        json={"nombre_empresa": "Empresa Dos", "email": "admin@dos.com", "password": PASSWORD},
        headers={"x-master-key": MASTER_KEY},
    )
    for _ in range(5):
        api.client.post("/api/usuarios/login", data={"username": "admin@cuentas.com", "password": "mala"})

    api.login("admin@dos.com", PASSWORD)


def test_login_correcto_reinicia_el_contador(api):
    api.crear_empresa("Empresa Cuentas", "admin@cuentas.com")
    for _ in range(4):
        api.client.post("/api/usuarios/login", data={"username": "admin@cuentas.com", "password": "mala"})
    api.login("admin@cuentas.com", PASSWORD)
    for _ in range(4):
        api.client.post("/api/usuarios/login", data={"username": "admin@cuentas.com", "password": "mala"})
    api.login("admin@cuentas.com", PASSWORD)
