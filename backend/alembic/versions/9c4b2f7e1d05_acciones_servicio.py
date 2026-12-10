"""acciones_servicio

Acciones remotas (reiniciar, parar, arrancar) pedidas desde el panel sobre servicios vigilados.
El agente las recoge en la respuesta del envío de métricas. Sirve también de registro de auditoría.

Revision ID: 9c4b2f7e1d05
Revises: 7a1e4c3d9b20
Create Date: 2026-12-10 19:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '9c4b2f7e1d05'
down_revision: Union[str, Sequence[str], None] = '7a1e4c3d9b20'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'acciones_servicio',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('servidor_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('servidores.id', ondelete='CASCADE'), nullable=False),
        sa.Column('usuario_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('usuarios.id', ondelete='SET NULL'), nullable=True),
        sa.Column('usuario_email', sa.String(length=255), nullable=True),
        sa.Column('origen', sa.String(length=20), nullable=False),
        sa.Column('nombre', sa.String(length=255), nullable=False),
        sa.Column('accion', sa.String(length=20), nullable=False),
        sa.Column('estado', sa.String(length=20), nullable=False),
        sa.Column('resultado', sa.String(length=500), nullable=True),
        sa.Column('creada', sa.DateTime(), nullable=False),
        sa.Column('enviada', sa.DateTime(), nullable=True),
        sa.Column('terminada', sa.DateTime(), nullable=True),
    )
    op.create_index('ix_acciones_servicio_servidor_id', 'acciones_servicio', ['servidor_id'])


def downgrade() -> None:
    op.drop_index('ix_acciones_servicio_servidor_id', table_name='acciones_servicio')
    op.drop_table('acciones_servicio')
