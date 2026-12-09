from sqlalchemy.orm import Session
import secrets
import hashlib

from app.models.models import Servidor, Usuario
from app.schemas.servidor import ServidorCreate


def hash_token(token: str) -> str:
    """Hash SHA-256 del token del agente (suficiente para tokens aleatorios de alta entropía)."""
    return hashlib.sha256(token.encode()).hexdigest()


def create_servidor(db: Session, servidor: ServidorCreate, empresa_id: str, admin: Usuario) -> tuple[Servidor, str]:
    """
    Crea un servidor con un token de autenticación aleatorio.
    En BD solo se persiste el hash SHA-256; se devuelve el servidor y el token
    en claro por separado para que el llamante lo muestre una única vez.
    """
    token_plano = secrets.token_urlsafe(32)

    db_servidor = Servidor(
        nombre=servidor.nombre,
        ip_direccion=servidor.ip_direccion,
        estado=servidor.estado,
        token_auth=hash_token(token_plano),
        empresa_id=empresa_id
    )

    # El admin que registra el servidor obtiene acceso automáticamente
    db_servidor.usuarios_con_acceso.append(admin)

    db.add(db_servidor)
    db.commit()
    db.refresh(db_servidor)

    return db_servidor, token_plano

def obtener_promedio_metricas_24h(db: Session, servidor_id):
    """Consulta la vista materializada continua de TimescaleDB para obtener promedios de las últimas 24h."""
    from sqlalchemy import text

    query = text("""
        SELECT
            AVG(cpu_avg) as cpu_avg,
            AVG(ram_avg) as ram_avg,
            AVG(disco_avg) as disco_avg
        FROM metricas_promedio_1h
        WHERE servidor_id = :servidor_id
          AND bucket >= NOW() - INTERVAL '24 hours'
    """)

    resultado = db.execute(query, {"servidor_id": str(servidor_id)}).fetchone()

    return resultado
