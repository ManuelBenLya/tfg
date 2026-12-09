"""cifrar_password_smtp

Cifra las contraseñas SMTP de las empresas que estuvieran guardadas en texto plano
(ver app/core/cifrado.py). La operación inversa las vuelve a dejar en claro.

Revision ID: 01f7e5865a57
Revises: 0731b49134cc
Create Date: 2026-12-09 23:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core.cifrado import cifrar, descifrar, esta_cifrado


# revision identifiers, used by Alembic.
revision: str = '01f7e5865a57'
down_revision: Union[str, Sequence[str], None] = '0731b49134cc'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _filas(connection):
    return connection.execute(
        sa.text("SELECT id, smtp_password FROM empresas WHERE smtp_password IS NOT NULL AND smtp_password <> ''")
    ).fetchall()


def upgrade() -> None:
    connection = op.get_bind()
    for empresa_id, password in _filas(connection):
        if not esta_cifrado(password):
            connection.execute(
                sa.text("UPDATE empresas SET smtp_password = :p WHERE id = :id"),
                {"p": cifrar(password), "id": empresa_id},
            )


def downgrade() -> None:
    connection = op.get_bind()
    for empresa_id, password in _filas(connection):
        if esta_cifrado(password):
            connection.execute(
                sa.text("UPDATE empresas SET smtp_password = :p WHERE id = :id"),
                {"p": descifrar(password), "id": empresa_id},
            )
