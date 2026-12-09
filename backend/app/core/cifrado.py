"""
Cifrado simétrico de secretos guardados en la base de datos (contraseña SMTP de cada empresa).

Se usa Fernet (AES-128-CBC + HMAC-SHA256) con una clave derivada de SECRET_KEY, así que no
hace falta configurar otra variable de entorno. Consecuencia: si se cambia SECRET_KEY, los
secretos cifrados con la clave anterior dejan de poder leerse y hay que volver a introducirlos.

Los valores cifrados llevan el prefijo "enc:" para distinguirlos de los antiguos en texto plano.
"""
import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings

PREFIJO = "enc:"


class SecretoIlegible(Exception):
    """El secreto se cifró con otra SECRET_KEY y no se puede descifrar."""


def _fernet() -> Fernet:
    clave = hashlib.sha256(b"smi-cifrado-secretos:" + settings.SECRET_KEY.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(clave))


def esta_cifrado(valor: str | None) -> bool:
    return bool(valor) and valor.startswith(PREFIJO)


def cifrar(valor: str) -> str:
    return PREFIJO + _fernet().encrypt(valor.encode()).decode()


def descifrar(valor: str | None) -> str | None:
    """Devuelve el secreto en claro. Los valores antiguos sin prefijo se devuelven tal cual."""
    if not valor:
        return valor
    if not esta_cifrado(valor):
        return valor
    try:
        return _fernet().decrypt(valor[len(PREFIJO):].encode()).decode()
    except InvalidToken as e:
        raise SecretoIlegible("No se puede descifrar: se cifró con otra SECRET_KEY") from e
