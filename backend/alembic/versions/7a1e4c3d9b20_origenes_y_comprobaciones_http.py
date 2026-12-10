"""origenes_y_comprobaciones_http

Los servicios vigilados pasan a tener origen (sistema, docker, kubernetes, http) y el último
detalle informado (imagen, réplicas, reinicios, código HTTP...). Un mismo nombre puede existir
en orígenes distintos. Añade la tabla de comprobaciones HTTP que ejecuta el agente.

Revision ID: 7a1e4c3d9b20
Revises: 5c2d8e9f1a3b
Create Date: 2026-12-10 16:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '7a1e4c3d9b20'
down_revision: Union[str, Sequence[str], None] = '5c2d8e9f1a3b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('servicios_vigilados',
                  sa.Column('origen', sa.String(length=20), nullable=False, server_default='sistema'))
    op.add_column('servicios_vigilados', sa.Column('detalle', sa.JSON(), nullable=True))
    op.drop_constraint('uq_servicio_vigilado', 'servicios_vigilados', type_='unique')
    op.create_unique_constraint('uq_servicio_vigilado', 'servicios_vigilados', ['servidor_id', 'origen', 'nombre'])

    op.create_table(
        'comprobaciones_http',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('servidor_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('servidores.id', ondelete='CASCADE'), nullable=False),
        sa.Column('nombre', sa.String(length=100), nullable=False),
        sa.Column('url', sa.String(length=500), nullable=False),
        sa.Column('codigo_esperado', sa.Integer(), nullable=True),
        sa.Column('latencia_max_ms', sa.Integer(), nullable=True),
        sa.Column('creada', sa.DateTime(), nullable=True),
        sa.UniqueConstraint('servidor_id', 'nombre', name='uq_comprobacion_http'),
    )
    op.create_index('ix_comprobaciones_http_servidor_id', 'comprobaciones_http', ['servidor_id'])


def downgrade() -> None:
    op.drop_index('ix_comprobaciones_http_servidor_id', table_name='comprobaciones_http')
    op.drop_table('comprobaciones_http')
    # Al volver atrás solo caben los servicios del sistema (la restricción única no tiene origen)
    op.execute("DELETE FROM servicios_vigilados WHERE origen <> 'sistema'")
    op.drop_constraint('uq_servicio_vigilado', 'servicios_vigilados', type_='unique')
    op.create_unique_constraint('uq_servicio_vigilado', 'servicios_vigilados', ['servidor_id', 'nombre'])
    op.drop_column('servicios_vigilados', 'detalle')
    op.drop_column('servicios_vigilados', 'origen')
