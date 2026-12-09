"""ram_porcentaje_e_indices

- metricas_hardware.ram_total_mb: el agente envía la RAM total para poder calcular el % de uso.
- servidores.umbral_ram pasa de MB absolutos a porcentaje (los valores antiguos > 100 se
  sustituyen por el 90 % por defecto).
- Índice (servidor_id, tiempo DESC) para las consultas por servidor (estado, gráficas, última lectura).
- metricas_promedio_1h se rehace con la media de % de RAM y de latencia. En TimescaleDB se
  activa la agregación en tiempo real (materialized_only = false): antes la última hora,
  aún sin materializar, no aparecía en el informe PDF.

Revision ID: 0731b49134cc
Revises: acbaa7e46914
Create Date: 2026-12-09 23:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0731b49134cc'
down_revision: Union[str, Sequence[str], None] = 'acbaa7e46914'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _hay_timescale(connection) -> bool:
    fila = connection.execute(sa.text("SELECT 1 FROM pg_extension WHERE extname = 'timescaledb'")).fetchone()
    return fila is not None


def _crear_vista_promedios(con_ram_pct: bool, timescale: bool) -> None:
    columnas_extra = """
                AVG(ram_usage_mb * 100.0 / NULLIF(ram_total_mb, 0)) AS ram_pct_avg,
                AVG(disk_usage_pct) AS disco_avg,
                AVG(network_latency_ms) AS red_avg""" if con_ram_pct else """
                AVG(disk_usage_pct) AS disco_avg"""

    if timescale:
        opciones = "timescaledb.continuous, timescaledb.materialized_only = false" if con_ram_pct else "timescaledb.continuous"
        op.execute(sa.text(f"""
            CREATE MATERIALIZED VIEW metricas_promedio_1h
            WITH ({opciones}) AS
            SELECT
                servidor_id,
                time_bucket('1 hour', tiempo) AS bucket,
                AVG(cpu_usage_pct) AS cpu_avg,
                AVG(ram_usage_mb) AS ram_avg,{columnas_extra}
            FROM metricas_hardware
            GROUP BY servidor_id, bucket
            WITH NO DATA;
        """))
        op.execute(sa.text("""
            SELECT add_continuous_aggregate_policy('metricas_promedio_1h',
                start_offset => INTERVAL '3 days',
                end_offset => INTERVAL '1 hour',
                schedule_interval => INTERVAL '1 hour');
        """))
        # Materializa ya el histórico que haya (la política solo cubre los últimos 3 días)
        op.execute(sa.text("CALL refresh_continuous_aggregate('metricas_promedio_1h', NULL, NULL);"))
    else:
        op.execute(sa.text(f"""
            CREATE VIEW metricas_promedio_1h AS
            SELECT
                servidor_id,
                date_trunc('hour', tiempo) AS bucket,
                AVG(cpu_usage_pct) AS cpu_avg,
                AVG(ram_usage_mb) AS ram_avg,{columnas_extra}
            FROM metricas_hardware
            GROUP BY servidor_id, bucket;
        """))


def _borrar_vista_promedios(timescale: bool) -> None:
    if timescale:
        op.execute(sa.text("DROP MATERIALIZED VIEW IF EXISTS metricas_promedio_1h CASCADE;"))
    else:
        op.execute(sa.text("DROP VIEW IF EXISTS metricas_promedio_1h CASCADE;"))


def upgrade() -> None:
    connection = op.get_bind()
    timescale = _hay_timescale(connection)

    op.add_column('metricas_hardware', sa.Column('ram_total_mb', sa.Float(), nullable=True))

    op.execute(sa.text("UPDATE servidores SET umbral_ram = 90.0 WHERE umbral_ram IS NULL OR umbral_ram > 100"))

    op.execute(sa.text(
        "CREATE INDEX IF NOT EXISTS ix_metricas_servidor_tiempo "
        "ON metricas_hardware (servidor_id, tiempo DESC)"
    ))

    # Las operaciones de continuous aggregates no pueden ejecutarse dentro de una transacción
    with op.get_context().autocommit_block():
        _borrar_vista_promedios(timescale)
        _crear_vista_promedios(con_ram_pct=True, timescale=timescale)


def downgrade() -> None:
    connection = op.get_bind()
    timescale = _hay_timescale(connection)

    with op.get_context().autocommit_block():
        _borrar_vista_promedios(timescale)
        _crear_vista_promedios(con_ram_pct=False, timescale=timescale)

    op.execute(sa.text("DROP INDEX IF EXISTS ix_metricas_servidor_tiempo"))
    # Vuelta aproximada al umbral en MB: el valor por defecto anterior
    op.execute(sa.text("UPDATE servidores SET umbral_ram = 16000.0 WHERE umbral_ram <= 100"))
    op.drop_column('metricas_hardware', 'ram_total_mb')
