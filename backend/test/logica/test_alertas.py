"""
Pruebas del motor de alertas (app/services/motor_alertas.py): se prueba el código
real de la aplicación, no una copia de la lógica dentro del test.
"""
from datetime import datetime, timedelta, timezone

import pytest

from app.models.models import Alerta, Empresa, Servidor
from app.services.motor_alertas import detectar_incidencias, evaluar_umbrales_y_alertar


def lectura(**valores) -> dict:
    base = {"cpu_usage_pct": 10.0, "ram_usage_mb": 1000.0, "ram_total_mb": 8000.0, "disk_usage_pct": 20.0, "network_latency_ms": 15.0}
    base.update(valores)
    return base


def servidor_con_umbrales(**umbrales) -> Servidor:
    valores = {"umbral_cpu": 90.0, "umbral_ram": 90.0, "umbral_disco": 90.0, "umbral_red": 500.0}
    valores.update(umbrales)
    return Servidor(nombre="SRV", ip_direccion="10.0.0.1", token_auth="hash", **valores)


# -------------------------------------------------------------------
# detectar_incidencias (función pura)
# -------------------------------------------------------------------
@pytest.mark.parametrize("cpu, esperada", [(89.9, False), (90.0, True), (95.5, True)])
def test_valores_limite_de_cpu(cpu, esperada):
    incidencias = detectar_incidencias(lectura(cpu_usage_pct=cpu), servidor_con_umbrales())
    assert (("cpu" in [c for c, _ in incidencias])) is esperada


def test_lectura_sana_no_genera_incidencias():
    assert detectar_incidencias(lectura(), servidor_con_umbrales()) == []


def test_detecta_todas_las_metricas_que_superan_el_umbral():
    """Regresión del if/elif: una CPU alta ocultaba las alertas de RAM, disco y red."""
    incidencias = detectar_incidencias(
        lectura(cpu_usage_pct=99, ram_usage_mb=7600, disk_usage_pct=95, network_latency_ms=800),
        servidor_con_umbrales(),
    )
    assert [c for c, _ in incidencias] == ["cpu", "ram", "disco", "red"]


def test_umbral_de_ram_es_un_porcentaje_de_la_ram_total():
    # 7.000 MB son el 87,5 % de 8 GB: no supera el 90 %...
    assert detectar_incidencias(lectura(ram_usage_mb=7000, ram_total_mb=8000), servidor_con_umbrales()) == []
    # ...pero los mismos 7.000 MB son el 95 % de una máquina de 7.368 MB
    incidencias = detectar_incidencias(lectura(ram_usage_mb=7000, ram_total_mb=7368), servidor_con_umbrales())
    assert [c for c, _ in incidencias] == ["ram"]
    assert "95.01%" in incidencias[0][1]


def test_sin_ram_total_no_se_evalua_la_ram():
    """Agentes antiguos no envían la RAM total: no se puede calcular el % y no se alerta."""
    assert detectar_incidencias(lectura(ram_usage_mb=999999, ram_total_mb=None), servidor_con_umbrales()) == []


def test_latencia_nula_no_genera_alerta():
    """Si el ping falla el agente envía None: no es una latencia de 0 ms ni una alerta."""
    assert detectar_incidencias(lectura(network_latency_ms=None), servidor_con_umbrales(umbral_red=0)) == []


def test_usa_los_umbrales_configurados_en_el_servidor():
    incidencias = detectar_incidencias(lectura(cpu_usage_pct=60), servidor_con_umbrales(umbral_cpu=50))
    assert [c for c, _ in incidencias] == ["cpu"]


def test_umbral_cero_es_valido_y_no_se_sustituye_por_el_valor_por_defecto():
    incidencias = detectar_incidencias(lectura(network_latency_ms=1), servidor_con_umbrales(umbral_red=0))
    assert "red" in [c for c, _ in incidencias]


def test_umbral_nulo_usa_el_valor_por_defecto():
    incidencias = detectar_incidencias(lectura(cpu_usage_pct=89), servidor_con_umbrales(umbral_cpu=None))
    assert incidencias == []


# -------------------------------------------------------------------
# evaluar_umbrales_y_alertar (persistencia + debouncing)
# -------------------------------------------------------------------
@pytest.fixture
def servidor(db_session):
    empresa = Empresa(nombre="Empresa Test")
    db_session.add(empresa)
    db_session.flush()
    srv = servidor_con_umbrales()
    srv.empresa_id = empresa.id
    db_session.add(srv)
    db_session.commit()
    return srv


def alertas_de(db_session, servidor):
    return db_session.query(Alerta).filter(Alerta.servidor_id == servidor.id).all()


def test_crea_una_alerta_por_categoria_y_una_sola_notificacion(db_session, servidor, notificaciones):
    creadas = evaluar_umbrales_y_alertar(db_session, lectura(cpu_usage_pct=99, disk_usage_pct=97), servidor.id)

    assert len(creadas) == 2
    assert len(alertas_de(db_session, servidor)) == 2
    assert len(notificaciones) == 1
    assert "CPU" in notificaciones[0][1] and "disco" in notificaciones[0][1]


def test_debouncing_evita_alertas_repetidas_en_15_minutos(db_session, servidor, notificaciones):
    evaluar_umbrales_y_alertar(db_session, lectura(cpu_usage_pct=99), servidor.id)
    repetidas = evaluar_umbrales_y_alertar(db_session, lectura(cpu_usage_pct=98), servidor.id)

    assert repetidas == []
    assert len(alertas_de(db_session, servidor)) == 1
    assert len(notificaciones) == 1


def test_debouncing_es_por_categoria(db_session, servidor, notificaciones):
    """Una alerta reciente de CPU no debe silenciar una alerta nueva de disco."""
    evaluar_umbrales_y_alertar(db_session, lectura(cpu_usage_pct=99), servidor.id)
    nuevas = evaluar_umbrales_y_alertar(db_session, lectura(cpu_usage_pct=99, disk_usage_pct=96), servidor.id)

    assert [a.mensaje.split(":")[0] for a in nuevas] == ["Espacio en disco casi lleno"]


def test_vuelve_a_alertar_pasados_15_minutos(db_session, servidor, notificaciones):
    evaluar_umbrales_y_alertar(db_session, lectura(cpu_usage_pct=99), servidor.id)
    alerta = alertas_de(db_session, servidor)[0]
    alerta.tiempo = datetime.now(timezone.utc) - timedelta(minutes=16)
    db_session.commit()

    nuevas = evaluar_umbrales_y_alertar(db_session, lectura(cpu_usage_pct=99), servidor.id)
    assert len(nuevas) == 1
    assert len(alertas_de(db_session, servidor)) == 2


def test_servidor_inexistente_no_falla(db_session, notificaciones):
    import uuid
    assert evaluar_umbrales_y_alertar(db_session, lectura(cpu_usage_pct=99), uuid.uuid4()) == []
    assert notificaciones == []


# -------------------------------------------------------------------
# Integración: el agente envía una métrica y se genera la alerta
# -------------------------------------------------------------------
def test_metrica_del_agente_dispara_alertas_en_segundo_plano(api):
    token = api.crear_empresa("Empresa A", "admin@a.com")
    srv = api.crear_servidor(token)

    r = api.enviar_metrica(srv["token_auth"], cpu_usage_pct=99, network_latency_ms=900)
    assert r.status_code == 201

    alertas = api.client.get("/api/alertas/pendientes", headers=api.auth(token)).json()
    assert len(alertas) == 2
