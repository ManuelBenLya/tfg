"""ciclo_de_vida_alertas

Las alertas pasan de ser avisos sueltos ("leida" sí o no) a problemas con principio y fin:
clave del problema, tipo, gravedad (aviso o crítico), estado (activa o resuelta), valor y
límite, cuándo se resolvió y cómo, y quién la reconoció. Solo puede haber una activa por
servidor y clave.

Los servidores ganan un límite de aviso por métrica (los umbral_* actuales pasan a ser los
críticos), la duración que debe mantenerse un problema para alertar, la alerta de
desconexión y el silencio de mantenimiento.

Las alertas existentes eran avisos sueltos del sistema anterior: quedan resueltas
(resolucion = 'migracion'), con la clave y la gravedad deducidas de su mensaje.

Revision ID: b3d8e1f4a2c6
Revises: 9c4b2f7e1d05
Create Date: 2026-12-10 23:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'b3d8e1f4a2c6'
down_revision: Union[str, Sequence[str], None] = '9c4b2f7e1d05'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- Servidores: límites de aviso, duración, desconexión y silencio ---
    for metrica in ('cpu', 'ram', 'disco', 'red'):
        op.add_column('servidores', sa.Column(f'aviso_{metrica}', sa.Float(), nullable=True))
    op.add_column('servidores', sa.Column('alerta_duracion_min', sa.Integer(), nullable=False, server_default='5'))
    op.add_column('servidores', sa.Column('alerta_desconexion', sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column('servidores', sa.Column('silenciado_hasta', sa.DateTime(timezone=True), nullable=True))

    # El límite de aviso de los servidores existentes queda 10 puntos por debajo del crítico
    # (la latencia, al 60 %). Con un crítico de 10 o menos, aviso y crítico coinciden.
    op.execute(sa.text("""
        UPDATE servidores SET
            umbral_cpu = COALESCE(umbral_cpu, 90),
            umbral_ram = COALESCE(umbral_ram, 90),
            umbral_disco = COALESCE(umbral_disco, 90),
            umbral_red = COALESCE(umbral_red, 500)
    """))
    op.execute(sa.text("""
        UPDATE servidores SET
            aviso_cpu = CASE WHEN umbral_cpu > 10 THEN umbral_cpu - 10 ELSE umbral_cpu END,
            aviso_ram = CASE WHEN umbral_ram > 10 THEN umbral_ram - 10 ELSE umbral_ram END,
            aviso_disco = CASE WHEN umbral_disco > 10 THEN umbral_disco - 10 ELSE umbral_disco END,
            aviso_red = umbral_red * 0.6
    """))

    # --- Alertas: ciclo de vida ---
    op.add_column('alertas', sa.Column('clave', sa.String(length=400), nullable=True))
    op.add_column('alertas', sa.Column('tipo', sa.String(length=20), nullable=True))
    op.add_column('alertas', sa.Column('gravedad', sa.String(length=10), nullable=True))
    op.add_column('alertas', sa.Column('estado', sa.String(length=10), nullable=True))
    op.add_column('alertas', sa.Column('valor', sa.Float(), nullable=True))
    op.add_column('alertas', sa.Column('limite', sa.Float(), nullable=True))
    op.add_column('alertas', sa.Column('ultima_vez', sa.DateTime(timezone=True), nullable=True))
    op.add_column('alertas', sa.Column('resuelta_en', sa.DateTime(timezone=True), nullable=True))
    op.add_column('alertas', sa.Column('resolucion', sa.String(length=20), nullable=True))
    op.add_column('alertas', sa.Column('reconocida_por_id', postgresql.UUID(as_uuid=True),
                                       sa.ForeignKey('usuarios.id', ondelete='SET NULL'), nullable=True))
    op.add_column('alertas', sa.Column('reconocida_por_email', sa.String(length=255), nullable=True))
    op.add_column('alertas', sa.Column('reconocida_en', sa.DateTime(timezone=True), nullable=True))
    op.add_column('alertas', sa.Column('silenciada', sa.Boolean(), nullable=False, server_default=sa.false()))

    # La categoría de las alertas antiguas solo estaba en el prefijo del mensaje
    op.execute(sa.text("""
        UPDATE alertas SET
            clave = CASE
                WHEN mensaje LIKE 'Uso de CPU crítico%' THEN 'cpu'
                WHEN mensaje LIKE 'Consumo de RAM elevado%' THEN 'ram'
                WHEN mensaje LIKE 'Espacio en disco casi lleno%' THEN 'disco'
                WHEN mensaje LIKE 'Latencia de red inusual%' THEN 'red'
                WHEN mensaje LIKE 'Servicio vigilado %' THEN 'servicio'
                ELSE 'otra'
            END,
            tipo = CASE WHEN mensaje LIKE 'Servicio vigilado %' THEN 'servicio' ELSE 'umbral' END,
            gravedad = CASE
                WHEN mensaje LIKE 'Servicio vigilado %' AND mensaje LIKE '%está degradado%' THEN 'aviso'
                ELSE 'critico'
            END,
            estado = 'resuelta',
            resolucion = 'migracion',
            ultima_vez = tiempo,
            resuelta_en = tiempo
    """))
    for columna in ('clave', 'tipo', 'gravedad', 'estado'):
        op.alter_column('alertas', columna, nullable=False)

    op.drop_column('alertas', 'leida')
    op.create_index(
        'uq_alertas_activa', 'alertas', ['servidor_id', 'clave'], unique=True,
        postgresql_where=sa.text("estado = 'activa'"),
    )
    op.create_index('ix_alertas_servidor_estado', 'alertas', ['servidor_id', 'estado'])


def downgrade() -> None:
    op.drop_index('ix_alertas_servidor_estado', table_name='alertas')
    op.drop_index('uq_alertas_activa', table_name='alertas')
    op.add_column('alertas', sa.Column('leida', sa.Boolean(), nullable=True))
    op.execute(sa.text("UPDATE alertas SET leida = (estado = 'resuelta')"))
    for columna in ('silenciada', 'reconocida_en', 'reconocida_por_email', 'reconocida_por_id', 'resolucion',
                    'resuelta_en', 'ultima_vez', 'limite', 'valor', 'estado', 'gravedad', 'tipo', 'clave'):
        op.drop_column('alertas', columna)

    for columna in ('silenciado_hasta', 'alerta_desconexion', 'alerta_duracion_min',
                    'aviso_red', 'aviso_disco', 'aviso_ram', 'aviso_cpu'):
        op.drop_column('servidores', columna)
