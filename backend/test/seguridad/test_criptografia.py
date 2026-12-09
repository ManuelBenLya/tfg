import hashlib
import uuid

from app.core.security import get_password_hash, verify_password
from app.models.models import Servidor


def test_password_hashing():
    """Valida que el hash se genere correctamente y la contraseña sea verificable."""
    password = "MiPasswordSeguro123"
    hashed = get_password_hash(password)

    assert hashed != password
    assert verify_password(password, hashed) is True
    assert verify_password("PasswordFalso", hashed) is False


def test_password_de_mas_de_72_bytes_se_verifica():
    """bcrypt solo usa 72 bytes: la app trunca de forma consistente al generar y al verificar."""
    password = "ñ" * 60  # 120 bytes en UTF-8
    assert verify_password(password, get_password_hash(password)) is True


def test_token_del_agente_se_guarda_hasheado(api, db_session):
    """En BD solo debe existir el hash SHA-256 del token; el texto plano solo viaja en la respuesta."""
    token_admin = api.crear_empresa("Empresa A", "admin@a.com")
    creado = api.crear_servidor(token_admin)

    token_plano = creado["token_auth"]
    assert len(token_plano) >= 40

    en_bd = db_session.query(Servidor).filter(Servidor.id == uuid.UUID(creado["id"])).one()
    assert en_bd.token_auth == hashlib.sha256(token_plano.encode()).hexdigest()
    assert en_bd.token_auth != token_plano


def test_agente_se_autentica_con_el_token_y_rechaza_tokens_invalidos(api):
    token_admin = api.crear_empresa("Empresa A", "admin@a.com")
    creado = api.crear_servidor(token_admin)

    assert api.enviar_metrica(creado["token_auth"]).status_code == 201
    assert api.enviar_metrica("token-inventado").status_code == 401
    # El hash almacenado tampoco sirve como credencial
    hash_bd = hashlib.sha256(creado["token_auth"].encode()).hexdigest()
    assert api.enviar_metrica(hash_bd).status_code == 401
