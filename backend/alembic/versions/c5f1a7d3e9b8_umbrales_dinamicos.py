"""umbrales_dinamicos

Línea base de cada servidor por franja horaria (hora del día, laborable o fin de semana):
percentiles 5, 50 y 95 de CPU, RAM y latencia de los últimos 28 días, para detectar valores
inusuales para la hora (app/services/lineas_base.py). Los servidores ganan la opción de
activarlo y la sensibilidad.

Revision ID: c5f1a7d3e9b8
Revises: b3d8e1f4a2c6
Create Date: 2026-12-11 01:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'c5f1a7d3e9b8'
down_revision: Union[str, Sequence[str], None] = 'b3d8e1f4a2c6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('servidores', sa.Column('anomalias_activas', sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column('servidores', sa.Column('sensibilidad', sa.String(length=10), nullable=False, server_default='media'))
    op.create_table(
        'lineas_base',
        sa.Column('servidor_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('servidores.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('metrica', sa.String(length=10), primary_key=True),
        sa.Column('franja', sa.Integer(), primary_key=True),
        sa.Column('q05', sa.Float(), nullable=False),
        sa.Column('q50', sa.Float(), nullable=False),
        sa.Column('q95', sa.Float(), nullable=False),
        sa.Column('muestras', sa.Integer(), nullable=False),
        sa.Column('dias', sa.Integer(), nullable=False),
        sa.Column('estado', sa.String(length=15), nullable=False),
        sa.Column('calculada_en', sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table('lineas_base')
    op.drop_column('servidores', 'sensibilidad')
    op.drop_column('servidores', 'anomalias_activas')
