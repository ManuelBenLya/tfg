"""
Configuración SMTP por empresa: la contraseña se guarda cifrada y nunca se devuelve.
"""
import pytest

from app.core import cifrado
from app.models.models import Empresa
from app.services.notificador import configuracion_smtp

SMTP = {
    "smtp_host": "smtp.ejemplo.com",
    "smtp_port": 587,
    "smtp_user": "alertas@ejemplo.com",
    "smtp_password": "secreto-smtp",
    "smtp_from": "",
}


@pytest.fixture
def admin(api):
    return api.crear_empresa("Empresa SMTP", "admin@smtp.com")


def test_password_smtp_se_guarda_cifrada_y_no_se_devuelve(api, admin, db_session):
    r = api.client.put("/api/usuarios/empresa/smtp", json=SMTP, headers=api.auth(admin))
    assert r.status_code == 200

    empresa = db_session.query(Empresa).one()
    assert empresa.smtp_password.startswith("enc:")
    assert "secreto-smtp" not in empresa.smtp_password

    datos = api.client.get("/api/usuarios/empresa/smtp", headers=api.auth(admin)).json()
    assert datos["has_password"] is True
    assert "smtp_password" not in datos
    assert datos["smtp_from"] is None  # vacío = usar el usuario como remitente

    config = configuracion_smtp(empresa)
    assert config.password == "secreto-smtp"
    assert config.remitente == "alertas@ejemplo.com"


def test_password_vacia_mantiene_la_guardada(api, admin, db_session):
    api.client.put("/api/usuarios/empresa/smtp", json=SMTP, headers=api.auth(admin))
    api.client.put("/api/usuarios/empresa/smtp", json=dict(SMTP, smtp_password="", smtp_port=465), headers=api.auth(admin))

    db_session.expire_all()
    empresa = db_session.query(Empresa).one()
    assert empresa.smtp_port == 465
    assert configuracion_smtp(empresa).password == "secreto-smtp"


def test_servidor_vacio_borra_la_configuracion(api, admin, db_session):
    api.client.put("/api/usuarios/empresa/smtp", json=SMTP, headers=api.auth(admin))
    r = api.client.put("/api/usuarios/empresa/smtp", json=dict(SMTP, smtp_host=""), headers=api.auth(admin))
    assert r.status_code == 200

    db_session.expire_all()
    empresa = db_session.query(Empresa).one()
    assert empresa.smtp_host is None and empresa.smtp_password is None


def test_puerto_no_valido_se_rechaza(api, admin):
    r = api.client.put("/api/usuarios/empresa/smtp", json=dict(SMTP, smtp_port=70000), headers=api.auth(admin))
    assert r.status_code == 422


def test_tecnico_no_puede_ver_ni_cambiar_el_smtp(api, admin):
    _, tecnico = api.crear_empleado(admin, "tec@smtp.com")
    assert api.client.get("/api/usuarios/empresa/smtp", headers=api.auth(tecnico)).status_code == 403
    assert api.client.put("/api/usuarios/empresa/smtp", json=SMTP, headers=api.auth(tecnico)).status_code == 403


def test_cifrado_ida_y_vuelta_y_valores_antiguos_en_claro():
    cifrada = cifrado.cifrar("mi-clave")
    assert cifrada != "mi-clave" and cifrado.esta_cifrado(cifrada)
    assert cifrado.descifrar(cifrada) == "mi-clave"
    # Las contraseñas guardadas antes de cifrar se leen tal cual
    assert cifrado.descifrar("clave-antigua") == "clave-antigua"


def test_secreto_cifrado_con_otra_clave_no_se_puede_leer(monkeypatch):
    from app.core.config import settings

    cifrada = cifrado.cifrar("mi-clave")
    monkeypatch.setattr(settings, "SECRET_KEY", "otra-clave-distinta-" + "y" * 32)
    with pytest.raises(cifrado.SecretoIlegible):
        cifrado.descifrar(cifrada)


def test_prueba_smtp_sin_configuracion_informa_del_error(api, admin, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "SMTP_USER", "")
    r = api.client.post("/api/usuarios/empresa/smtp/prueba", headers=api.auth(admin))
    assert r.status_code == 400
