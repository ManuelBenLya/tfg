"""servicios_vigilados

Añade la última lista de servicios que envía el agente (servidores.servicios_json) y la tabla
de servicios vigilados, cuyo cambio a fallido/detenido genera alertas.

Revision ID: 5c2d8e9f1a3b
Revises: 01f7e5865a57
Create Date: 2026-12-10 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '5c2d8e9f1a3b'
down_revision: Union[str, Sequence[str], None] = '01f7e5865a57'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('servidores', sa.Column('servicios_json', sa.JSON(), nullable=True))
    op.add_column('servidores', sa.Column('servicios_actualizado', sa.DateTime(), nullable=True))

    op.create_table(
        'servicios_vigilados',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('servidor_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('servidores.id', ondelete='CASCADE'), nullable=False),
        sa.Column('nombre', sa.String(length=255), nullable=False),
        sa.Column('descripcion', sa.String(length=500), nullable=True),
        sa.Column('estado', sa.String(length=20), nullable=True),
        sa.Column('arranque', sa.String(length=20), nullable=True),
        sa.Column('actualizado', sa.DateTime(), nullable=True),
        sa.Column('cambio_estado', sa.DateTime(), nullable=True),
        sa.UniqueConstraint('servidor_id', 'nombre', name='uq_servicio_vigilado'),
    )
    op.create_index('ix_servicios_vigilados_servidor_id', 'servicios_vigilados', ['servidor_id'])


def downgrade() -> None:
    op.drop_index('ix_servicios_vigilados_servidor_id', table_name='servicios_vigilados')
    op.drop_table('servicios_vigilados')
    op.drop_column('servidores', 'servicios_actualizado')
    op.drop_column('servidores', 'servicios_json')
