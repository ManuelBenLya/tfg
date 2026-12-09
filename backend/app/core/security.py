from datetime import datetime, timedelta, timezone
import hashlib

import jwt
from passlib.context import CryptContext

from app.core.config import settings

SECRET_KEY = settings.SECRET_KEY
ALGORITHM = settings.ALGORITHM
ACCESS_TOKEN_EXPIRE_MINUTES = settings.ACCESS_TOKEN_EXPIRE_MINUTES

# Tipos de token: uno de sesión no sirve para restablecer la contraseña ni al revés
TIPO_SESION = "sesion"
TIPO_RESET = "reset"

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def get_password_hash(password: str) -> str:
    """Genera el hash bcrypt de una contraseña, truncando a 72 bytes (límite del algoritmo bcrypt)."""
    encoded_password = password.encode('utf-8')[:72]
    return pwd_context.hash(encoded_password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifica una contraseña en texto plano contra su hash bcrypt almacenado."""
    encoded_password = plain_password.encode('utf-8')[:72]
    return pwd_context.verify(encoded_password, hashed_password)


def huella_password(password_hash: str) -> str:
    """
    Huella corta del hash de la contraseña que viaja dentro de los tokens (claim "pv").
    Al cambiar la contraseña cambia la huella, de modo que todas las sesiones abiertas y
    los enlaces de restablecimiento ya usados dejan de ser válidos sin guardar nada en BD.
    """
    return hashlib.sha256(password_hash.encode()).hexdigest()[:16]


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    """Genera un JWT firmado con HS256, incluyendo un claim 'exp' de expiración."""
    to_encode = data.copy()

    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def crear_token_sesion(email: str, password_hash: str) -> str:
    return create_access_token(
        {"sub": email, "tipo": TIPO_SESION, "pv": huella_password(password_hash)},
        timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    )


def crear_token_reset(email: str, password_hash: str) -> str:
    return create_access_token(
        {"sub": email, "tipo": TIPO_RESET, "pv": huella_password(password_hash)},
        timedelta(minutes=settings.RESET_TOKEN_EXPIRE_MINUTES),
    )


def decodificar_token(token: str, tipo: str) -> dict:
    """Decodifica y valida firma, caducidad y tipo. Lanza jwt.InvalidTokenError si algo falla."""
    payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    if payload.get("tipo") != tipo or not payload.get("sub") or not payload.get("pv"):
        raise jwt.InvalidTokenError("Token de tipo incorrecto o incompleto")
    return payload
