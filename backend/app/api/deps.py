import hmac
import re
import unicodedata

from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jwt.exceptions import InvalidTokenError
from sqlalchemy.orm import Session

from app.core.security import TIPO_SESION, decodificar_token, huella_password
from app.db.database import get_db
from app.models.enums import RolUsuario
from app.models.models import Usuario

# tokenUrl debe coincidir con la ruta real del endpoint de login para que Swagger UI lo detecte
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/usuarios/login")

def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):
    """
    Dependencia de inyección que intercepta el JWT del header Authorization,
    lo decodifica y devuelve el usuario autenticado.
    Bloquea con HTTP 401 si el token es inválido, ha caducado, el usuario no existe
    o su contraseña ha cambiado desde que se emitió el token.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="No se pudieron validar las credenciales",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = decodificar_token(token, TIPO_SESION)
    except InvalidTokenError:
        raise credentials_exception

    usuario = db.query(Usuario).filter(Usuario.email == payload["sub"]).first()
    if usuario is None:
        raise credentials_exception

    # Si la contraseña cambió, las sesiones emitidas antes dejan de valer
    if not hmac.compare_digest(payload["pv"], huella_password(usuario.password_hash)):
        raise credentials_exception

    return usuario


def require_admin(current_user: Usuario = Depends(get_current_user)) -> Usuario:
    """
    Dependencia reutilizable que garantiza que el usuario autenticado posee rol de administrador.
    Úsala con Depends(require_admin) en endpoints que requieran permisos elevados.
    """
    if current_user.rol != RolUsuario.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Se requieren permisos de administrador."
        )
    return current_user


def ip_cliente(request: Request) -> Optional[str]:
    """
    IP de quien hace la petición. Detrás del proxy de Render llega en X-Forwarded-For y uvicorn
    la pone en request.client al arrancar con --proxy-headers (ver docker-entrypoint.sh).
    """
    return request.client.host if request.client else None


def nombre_fichero(texto: str, por_defecto: str = "fichero") -> str:
    """
    Nombre seguro para la cabecera Content-Disposition (evita inyectar cabeceras): solo letras,
    números, guiones y guiones bajos; las letras con tilde se quedan sin ella.
    """
    ascii_ = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"_+", "_", re.sub(r"[^A-Za-z0-9_-]", "_", ascii_)).strip("_") or por_defecto
