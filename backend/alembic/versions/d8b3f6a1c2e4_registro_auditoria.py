"""registro_auditoria

Registro de auditoría por empresa: quién hizo qué, cuándo y desde qué IP (cambios de
configuración con el antes y el después, gestión de alertas, accesos e informes).

Revision ID: d8b3f6a1c2e4
Revises: c5f1a7d3e9b8
Create Date: 2026-12-11 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'd8b3f6a1c2e4'
down_revision: Union[str, Sequence[str], None] = 'c5f1a7d3e9b8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'registros_auditoria',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('empresa_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('empresas.id', ondelete='CASCADE'), nullable=False),
        sa.Column('momento', sa.DateTime(timezone=True), nullable=False),
        sa.Column('usuario_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('usuarios.id', ondelete='SET NULL'), nullable=True),
        sa.Column('usuario_email', sa.String(length=255), nullable=True),
        sa.Column('categoria', sa.String(length=20), nullable=False),
        sa.Column('accion', sa.String(length=40), nullable=False),
        sa.Column('objetivo_tipo', sa.String(length=20), nullable=True),
        sa.Column('objetivo_id', sa.String(length=64), nullable=True),
        sa.Column('objetivo_nombre', sa.String(length=255), nullable=True),
        sa.Column('detalle', sa.String(length=500), nullable=False),
        sa.Column('cambios', sa.JSON(), nullable=True),
        sa.Column('ip', sa.String(length=45), nullable=True),
    )
    op.create_index('ix_auditoria_empresa_momento', 'registros_auditoria', ['empresa_id', 'momento'])


def downgrade() -> None:
    op.drop_index('ix_auditoria_empresa_momento', table_name='registros_auditoria')
    op.drop_table('registros_auditoria')
