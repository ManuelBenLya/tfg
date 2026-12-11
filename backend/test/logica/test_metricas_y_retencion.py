"""
Series agregadas para las gráficas, fechas en UTC, validación de lecturas y retención de datos.
"""
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.core.tiempo import a_utc_sin_zona
from app.models.models import Alerta, MetricaHardware
from app.services.mantenimiento import purgar_datos_antiguos


@pytest.fixture
def admin_y_servidor(api):
    token = api.crear_empresa("Empresa Series", "admin@series.com")
    servidor = api.crear_servidor(token, "SRV-SERIE")
    return token, servidor


def test_serie_agrega_las_lecturas_por_intervalo(api, admin_y_servidor):
    token, servidor = admin_y_servidor
    for cpu in (10.0, 20.0, 30.0):
        assert api.enviar_metrica(servidor["token_auth"], cpu_usage_pct=cpu).status_code == 201

    r = api.client.get("/api/metricas/serie", params={"rango": "1h"}, headers=api.auth(token))
    assert r.status_code == 200
    datos = r.json()
    assert datos["intervalo_segundos"] == 30
    # Las tres lecturas caen en uno o dos intervalos de 30 s; en total son 3 muestras de media 20 %
    assert sum(p["muestras"] for p in datos["puntos"]) == 3
    media = sum(p["cpu_usage_pct"] * p["muestras"] for p in datos["puntos"]) / 3
    assert media == pytest.approx(20.0)
    # % de RAM calculado a partir de la RAM total (1000 de 8000 MB)
    assert datos["puntos"][0]["ram_usage_pct"] == pytest.approx(12.5)


@pytest.mark.parametrize("rango,intervalo", [("15m", 10), ("1h", 30), ("24h", 600), ("7d", 3600)])
def test_cada_rango_tiene_su_intervalo(api, admin_y_servidor, rango, intervalo):
    token, _ = admin_y_servidor
    r = api.client.get("/api/metricas/serie", params={"rango": rango}, headers=api.auth(token))
    assert r.status_code == 200
    assert r.json()["intervalo_segundos"] == intervalo


def test_rango_no_valido_devuelve_422(api, admin_y_servidor):
    token, _ = admin_y_servidor
    r = api.client.get("/api/metricas/serie", params={"rango": "1y"}, headers=api.auth(token))
    assert r.status_code == 422


def test_fechas_se_devuelven_con_zona_horaria_utc(api, admin_y_servidor):
    """Sin zona horaria el navegador interpretaba la hora UTC como hora local (desfase de 1-2 h)."""
    token, servidor = admin_y_servidor
    api.enviar_metrica(servidor["token_auth"])

    serie = api.client.get("/api/metricas/serie", params={"rango": "15m"}, headers=api.auth(token)).json()
    ultimas = api.client.get("/api/metricas/ultimas", headers=api.auth(token)).json()
    historial = api.client.get(f"/api/metricas/{servidor['id']}", headers=api.auth(token)).json()

    for fecha in (serie["puntos"][0]["tiempo"], ultimas[0]["tiempo"], historial[0]["tiempo"]):
        assert fecha.endswith("+00:00"), fecha
        momento = datetime.fromisoformat(fecha)
        assert abs(datetime.now(timezone.utc) - momento) < timedelta(minutes=1)


def test_ultimas_devuelve_la_lectura_mas_reciente_de_cada_servidor(api, admin_y_servidor):
    token, servidor = admin_y_servidor
    otro = api.crear_servidor(token, "SRV-OTRO")
    api.enviar_metrica(servidor["token_auth"], cpu_usage_pct=11.0)
    api.enviar_metrica(servidor["token_auth"], cpu_usage_pct=22.0)
    api.enviar_metrica(otro["token_auth"], cpu_usage_pct=33.0)

    r = api.client.get("/api/metricas/ultimas", headers=api.auth(token))
    assert r.status_code == 200
    por_servidor = {m["servidor_id"]: m for m in r.json()}
    assert por_servidor[servidor["id"]]["cpu_usage_pct"] == 22.0
    assert por_servidor[otro["id"]]["cpu_usage_pct"] == 33.0
    assert por_servidor[otro["id"]]["ram_usage_pct"] == pytest.approx(12.5)


@pytest.mark.parametrize("campo,valor", [
    ("cpu_usage_pct", 150.0),
    ("cpu_usage_pct", -1.0),
    ("disk_usage_pct", 101.0),
    ("ram_usage_mb", -5.0),
    ("ram_total_mb", 0.0),
])
def test_lecturas_fuera_de_rango_se_rechazan(api, admin_y_servidor, campo, valor):
    _, servidor = admin_y_servidor
    assert api.enviar_metrica(servidor["token_auth"], **{campo: valor}).status_code == 422


def test_latencia_nula_y_agente_antiguo_sin_ram_total_se_aceptan(api, admin_y_servidor):
    token, servidor = admin_y_servidor
    r = api.enviar_metrica(servidor["token_auth"], network_latency_ms=None, ram_total_mb=None)
    assert r.status_code == 201

    ultima = api.client.get("/api/metricas/ultimas", headers=api.auth(token)).json()[0]
    assert ultima["network_latency_ms"] is None
    assert ultima["ram_usage_pct"] is None


def test_lectura_reenviada_antigua_se_guarda_pero_no_alerta(api, admin_y_servidor, notificaciones):
    """El agente reenvía lo que guardó durante una caída: no debe avisar de problemas pasados."""
    token, servidor = admin_y_servidor
    hace_una_hora = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    r = api.enviar_metrica(servidor["token_auth"], cpu_usage_pct=99.0, tiempo=hace_una_hora)
    assert r.status_code == 201

    historial = api.client.get(f"/api/metricas/{servidor['id']}", headers=api.auth(token)).json()
    assert len(historial) == 1
    assert notificaciones == []
    assert api.client.get("/api/alertas/pendientes", headers=api.auth(token)).json() == []


def test_lectura_con_fecha_futura_usa_la_hora_del_servidor(api, admin_y_servidor):
    token, servidor = admin_y_servidor
    futuro = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    api.enviar_metrica(servidor["token_auth"], tiempo=futuro)

    fecha = api.client.get("/api/metricas/ultimas", headers=api.auth(token)).json()[0]["tiempo"]
    assert abs(datetime.now(timezone.utc) - datetime.fromisoformat(fecha)) < timedelta(minutes=1)


def test_servidor_pasa_a_online_al_recibir_metricas(api, admin_y_servidor):
    token, servidor = admin_y_servidor
    listado = api.client.get("/api/servidores/", headers=api.auth(token)).json()
    assert listado[0]["estado"] == "Offline"

    api.enviar_metrica(servidor["token_auth"])
    listado = api.client.get("/api/servidores/", headers=api.auth(token)).json()
    assert listado[0]["estado"] == "Online"


# -------------------------------------------------------------------
# Retención de datos
# -------------------------------------------------------------------
def test_purga_borra_metricas_y_alertas_resueltas_antiguas(api, admin_y_servidor, db_session):
    _, servidor = admin_y_servidor
    servidor_id = uuid.UUID(servidor["id"])
    ahora = datetime.now(timezone.utc)

    def metrica(dias):
        return MetricaHardware(
            tiempo=a_utc_sin_zona(ahora - timedelta(days=dias)), servidor_id=servidor_id,
            cpu_usage_pct=1, ram_usage_mb=1, disk_usage_pct=1,
        )

    db_session.add_all([metrica(40), metrica(31), metrica(1)])
    def alerta(mensaje, estado, dias):
        return Alerta(servidor_id=servidor_id, clave=mensaje, tipo="umbral", gravedad="aviso", mensaje=mensaje,
                      estado=estado, tiempo=ahora - timedelta(days=dias))

    db_session.add_all([
        alerta("resuelta antigua", "resuelta", 100),
        alerta("activa antigua", "activa", 100),
        alerta("resuelta reciente", "resuelta", 5),
    ])
    db_session.commit()

    assert purgar_datos_antiguos(db_session) == {"metricas": 2, "alertas": 1, "auditoria": 0}

    assert db_session.query(MetricaHardware).count() == 1
    # Las alertas activas nunca se borran, por antiguas que sean
    assert sorted(a.mensaje for a in db_session.query(Alerta)) == ["activa antigua", "resuelta reciente"]


def test_retencion_desactivada_no_borra_nada(api, admin_y_servidor, db_session, monkeypatch):
    from app.core.config import settings

    _, servidor = admin_y_servidor
    monkeypatch.setattr(settings, "RETENCION_METRICAS_DIAS", 0)
    monkeypatch.setattr(settings, "RETENCION_ALERTAS_DIAS", 0)
    db_session.add(MetricaHardware(
        tiempo=a_utc_sin_zona(datetime.now(timezone.utc) - timedelta(days=400)),
        servidor_id=uuid.UUID(servidor["id"]), cpu_usage_pct=1, ram_usage_mb=1, disk_usage_pct=1,
    ))
    db_session.commit()

    assert purgar_datos_antiguos(db_session) == {"metricas": 0, "alertas": 0, "auditoria": 0}
    assert db_session.query(MetricaHardware).count() == 1
