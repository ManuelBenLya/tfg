"""
Pruebas de los umbrales dinámicos (app/services/lineas_base.py) y de cómo el motor de alertas
los combina con los límites fijos: franjas horarias, percentiles, aprendizaje, franjas
irregulares (un servidor que a la misma hora unos días está al 5 % y otros al 90 %) y anomalías.
"""
import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.core.tiempo import a_utc, a_utc_sin_zona, ahora_utc
from app.models.models import Alerta, Empresa, LineaBase, MetricaHardware, Servidor
from app.services import lineas_base
from app.services.lineas_base import (
    calcular_banda, describir_franja, es_anomala, estado_efectivo, franja, limite_normal, recalcular,
)
from app.services.motor_alertas import combinar, evaluar_alertas

MADRID = ZoneInfo("Europe/Madrid")


def local(dia: int, hora: int, minuto: int = 0, mes: int = 11) -> datetime:
    return datetime(2026, mes, dia, hora, minuto, tzinfo=MADRID)


# -------------------------------------------------------------------
# Franjas horarias
# -------------------------------------------------------------------
@pytest.mark.parametrize("momento, esperada", [
    (local(17, 3, 30), 3),               # martes de invierno (UTC+1)
    (local(14, 7, 6, mes=7), 7),         # martes de verano (UTC+2)
    (local(21, 14, 10), 24 + 14),        # sábado
    (local(22, 23, 59), 24 + 23),        # domingo
    (local(23, 0, 0), 0),                # lunes a medianoche
])
def test_la_franja_usa_la_hora_peninsular_y_separa_el_fin_de_semana(momento, esperada):
    assert franja(momento) == esperada
    # Da igual cómo venga el instante: con zona, en UTC o en UTC sin zona (como en la BD)
    assert franja(a_utc(momento)) == franja(a_utc_sin_zona(momento)) == esperada


def test_descripcion_de_la_franja():
    assert describir_franja(3) == "los laborables a las 03:00"
    assert describir_franja(24 + 14) == "los fines de semana a las 14:00"


# -------------------------------------------------------------------
# Banda de una franja (funciones puras)
# -------------------------------------------------------------------
def test_una_franja_estable_con_datos_suficientes_esta_lista():
    banda = calcular_banda("cpu", [8.0, 9.0, 10.0, 11.0, 12.0] * 8, dias=6)
    assert banda.estado == "lista"
    assert banda.q05 == pytest.approx(8.0) and banda.q50 == pytest.approx(10.0) and banda.q95 == pytest.approx(12.0)


@pytest.mark.parametrize("muestras, dias", [(29, 6), (40, 4)])
def test_sin_muestras_o_dias_suficientes_sigue_aprendiendo(muestras, dias):
    assert calcular_banda("cpu", [10.0] * muestras, dias).estado == "aprendiendo"


def test_el_caso_5_y_90_a_la_misma_hora_es_una_franja_irregular():
    """A esa hora unos días está al 5 % y otros al 90 %: no hay un "normal" útil."""
    valores = [5.0] * 20 + [90.0] * 20
    assert calcular_banda("cpu", valores, dias=8).estado == "irregular"


def test_la_latencia_tiene_su_propio_margen_de_irregularidad():
    assert calcular_banda("red", [20.0] * 20 + [200.0] * 20, dias=8).estado == "lista"
    assert calcular_banda("red", [20.0] * 20 + [500.0] * 20, dias=8).estado == "irregular"


@pytest.mark.parametrize("sensibilidad, esperado", [("alta", 40.0), ("media", 50.0), ("baja", 70.0), (None, 50.0)])
def test_el_limite_depende_de_la_sensibilidad(sensibilidad, esperado):
    # q95 = 30, q50 = 10: alta 30 + 0,5·20, media 30 + 20, baja 30 + 2·20
    assert limite_normal("cpu", 10.0, 30.0, sensibilidad) == esperado


def test_el_limite_tiene_un_margen_minimo():
    # Un servidor muy estable (q95 = q50) no avisa por variar un punto
    assert limite_normal("cpu", 10.0, 10.0, "alta") == 20.0
    assert limite_normal("red", 40.0, 40.0, "alta") == 90.0


def test_una_franja_cuyo_limite_llega_al_aviso_fijo_ya_esta_cubierta():
    servidor = Servidor(aviso_cpu=80.0, umbral_cpu=95.0, sensibilidad="media")
    alta = LineaBase(metrica="cpu", q05=55.0, q50=60.0, q95=70.0, estado="lista")
    baja = LineaBase(metrica="cpu", q05=5.0, q50=10.0, q95=15.0, estado="lista")
    assert estado_efectivo(alta, servidor) == "cubierta"  # 70 + 10 = 80: ya lo vigila el aviso fijo
    assert estado_efectivo(baja, servidor) == "lista"
    assert estado_efectivo(LineaBase(metrica="cpu", q05=1, q50=1, q95=1, estado="irregular"), servidor) == "irregular"


@pytest.mark.parametrize("media, esperado", [
    (60.0, True),    # por encima del límite y del mínimo absoluto
    (25.0, None),    # por encima del límite (22), pero no llega al 30 % mínimo: no es nada grave
    (21.0, None),    # zona intermedia (histéresis): se mantiene lo que haya
    (17.0, False),   # por debajo de la mitad entre q95 y el límite: normal
    (None, None),
])
def test_cuando_es_anomalo(media, esperado):
    assert es_anomala("cpu", media, q95=12.0, limite=22.0) == esperado


@pytest.mark.parametrize("fijo, anomala, vigilada, esperado", [
    ("critico", True, True, ("critico", "umbral")),
    ("aviso", True, True, ("aviso", "umbral")),
    ("normal", True, True, ("aviso", "anomalia")),
    (None, True, True, ("aviso", "anomalia")),
    ("normal", False, True, ("normal", "umbral")),
    ("normal", None, True, (None, "umbral")),     # zona intermedia de la anomalía
    ("normal", None, False, ("normal", "umbral")),  # franja sin vigilar: solo los límites fijos
    (None, False, True, (None, "umbral")),
])
def test_combinar_limites_fijos_y_anomalias(fijo, anomala, vigilada, esperado):
    assert combinar(fijo, anomala, vigilada) == esperado


# -------------------------------------------------------------------
# Con lecturas guardadas
# -------------------------------------------------------------------
LECTURA_SANA = {
    "cpu_usage_pct": 10.0, "ram_usage_mb": 1000.0, "ram_total_mb": 8000.0, "disk_usage_pct": 20.0, "network_latency_ms": 15.0,
}
# Del lunes 9 al lunes 16 de noviembre: 6 días laborables
DIAS_HISTORIAL = [9, 10, 11, 12, 13, 16]


@pytest.fixture
def servidor(db_session):
    empresa = Empresa(nombre="Empresa Test")
    db_session.add(empresa)
    db_session.flush()
    srv = Servidor(nombre="SRV", ip_direccion="10.0.0.1", token_auth="hash", empresa_id=empresa.id)
    db_session.add(srv)
    db_session.commit()
    return srv


def insertar(db, servidor, desde: datetime, minutos: int, cada: int = 60, valor_cpu=None, **valores) -> datetime:
    """Una lectura cada `cada` segundos; `valor_cpu(i)` da la CPU de la lectura i. Devuelve la última hora."""
    filas = []
    t = desde
    for i in range(minutos * 60 // cada):
        t = desde + timedelta(seconds=cada * (i + 1))
        cpu = valor_cpu(i) if valor_cpu else valores.get("cpu_usage_pct", LECTURA_SANA["cpu_usage_pct"])
        filas.append({**LECTURA_SANA, **valores, "cpu_usage_pct": cpu, "servidor_id": servidor.id, "tiempo": a_utc_sin_zona(t)})
    db.bulk_insert_mappings(MetricaHardware, filas)
    db.commit()
    return t


def historial(db, servidor, dias=DIAS_HISTORIAL, hora=3, valor_cpu=lambda i: 8.0 + i % 5):
    """Una hora de lecturas a la misma hora de varios días (CPU entre 8 y 12 % por defecto)."""
    for dia in dias:
        insertar(db, servidor, local(dia, hora), 60, valor_cpu=valor_cpu)


def evaluar_tras(db, servidor, desde: datetime, minutos: int, **valores):
    """Lecturas cada 30 s durante unos minutos y evaluación al final, como tras cada lectura."""
    fin = insertar(db, servidor, desde, minutos, cada=30, **valores)
    return evaluar_alertas(db, servidor.id, ahora=fin), fin


def lineas(db, servidor, metrica="cpu") -> dict[int, LineaBase]:
    return {l.franja: l for l in db.query(LineaBase).filter_by(servidor_id=servidor.id, metrica=metrica)}


def alertas(db, servidor) -> list[Alerta]:
    return db.query(Alerta).filter(Alerta.servidor_id == servidor.id).order_by(Alerta.id).all()


def test_recalcular_agrupa_las_medias_de_10_minutos_por_franja(db_session, servidor):
    historial(db_session, servidor)
    assert recalcular(db_session, servidor, ahora=local(17, 3)) == 3  # cpu, ram y red de la franja 3

    linea = lineas(db_session, servidor)[3]
    # 6 medias de 10 minutos por día durante 6 días
    assert (linea.muestras, linea.dias, linea.estado) == (36, 6, "lista")
    assert 8.0 <= linea.q05 <= linea.q50 <= linea.q95 <= 12.0
    assert lineas(db_session, servidor, "ram")[3].q50 == pytest.approx(12.5)


def test_recalcular_ignora_lo_anterior_a_28_dias_y_reemplaza_lo_calculado(db_session, servidor):
    historial(db_session, servidor)
    recalcular(db_session, servidor, ahora=local(17, 3))
    # 30 días después ya no queda historial que usar
    assert recalcular(db_session, servidor, ahora=local(17, 3) + timedelta(days=30)) == 0
    assert lineas(db_session, servidor) == {}


def test_un_intervalo_con_pocas_lecturas_no_cuenta_como_muestra(db_session, servidor):
    for dia in DIAS_HISTORIAL:
        insertar(db_session, servidor, local(dia, 3), 60, cada=180)  # 3 lecturas por cada 10 min
    assert recalcular(db_session, servidor, ahora=local(17, 3)) == 0


def test_un_valor_inusual_para_la_hora_abre_una_anomalia(db_session, servidor, notificaciones):
    historial(db_session, servidor)
    recalcular(db_session, servidor, ahora=local(17, 3))

    # El martes a las 03:00 la CPU pasa al 60 %: por debajo del aviso fijo (80 %), pero muy por
    # encima de lo normal a esa hora (hasta un 12 %)
    eventos, _ = evaluar_tras(db_session, servidor, local(17, 3), 10, cpu_usage_pct=60.0)

    assert [(e.tipo, e.gravedad) for e in eventos] == [("nueva", "aviso")]
    [alerta] = alertas(db_session, servidor)
    assert (alerta.clave, alerta.tipo, alerta.gravedad) == ("cpu", "anomalia", "aviso")
    assert alerta.valor == pytest.approx(60.0) and alerta.limite == pytest.approx(lineas(db_session, servidor)[3].q95 + 10)
    assert alerta.mensaje.startswith("CPU inusual para la hora: 60 % de media en 10 min (lo normal los laborables a las 03:00: hasta 1")
    assert notificaciones[0][1].startswith("[AVISO] CPU inusual para la hora")


def test_la_anomalia_empieza_con_la_primera_lectura_inusual(db_session, servidor, notificaciones):
    historial(db_session, servidor)
    recalcular(db_session, servidor, ahora=local(17, 3))
    fin = insertar(db_session, servidor, local(17, 3), 2, cada=30)
    fin = insertar(db_session, servidor, fin, 1, cada=30, cpu_usage_pct=60.0)  # pico suelto: no cuenta
    fin = insertar(db_session, servidor, fin, 1, cada=30)

    # La carga empieza a las 03:04; la media de 10 minutos tarda en superar el límite
    eventos, _ = evaluar_tras(db_session, servidor, fin, 8, cpu_usage_pct=60.0)

    assert [e.tipo for e in eventos] == ["nueva"]
    [alerta] = alertas(db_session, servidor)
    assert a_utc(alerta.tiempo) == fin + timedelta(seconds=30)


def test_la_anomalia_se_resuelve_al_volver_a_lo_normal(db_session, servidor, notificaciones):
    historial(db_session, servidor)
    recalcular(db_session, servidor, ahora=local(17, 3))
    _, fin = evaluar_tras(db_session, servidor, local(17, 3), 10, cpu_usage_pct=60.0)

    eventos, _ = evaluar_tras(db_session, servidor, fin, 10, cpu_usage_pct=10.0)

    assert [e.tipo for e in eventos] == ["resuelta"]
    assert alertas(db_session, servidor)[0].estado == "resuelta"


def test_una_anomalia_que_supera_el_limite_critico_sube_en_la_misma_alerta(db_session, servidor, notificaciones):
    historial(db_session, servidor)
    recalcular(db_session, servidor, ahora=local(17, 3))
    _, fin = evaluar_tras(db_session, servidor, local(17, 3), 10, cpu_usage_pct=60.0)

    eventos, _ = evaluar_tras(db_session, servidor, fin, 5, cpu_usage_pct=97.0)

    assert [(e.tipo, e.gravedad) for e in eventos] == [("escalada", "critico")]
    [alerta] = alertas(db_session, servidor)
    assert (alerta.tipo, alerta.gravedad, alerta.limite) == ("umbral", "critico", 95.0)


def test_la_misma_carga_en_una_franja_irregular_no_avisa(db_session, servidor, notificaciones):
    """El caso del usuario: a las 14:00 unos días está al 5 % y otros al 90 %."""
    historial(db_session, servidor)
    for i, dia in enumerate(DIAS_HISTORIAL):
        insertar(db_session, servidor, local(dia, 14), 60, cpu_usage_pct=5.0 if i % 2 else 90.0)
    recalcular(db_session, servidor, ahora=local(17, 3))
    assert lineas(db_session, servidor)[14].estado == "irregular"

    eventos, _ = evaluar_tras(db_session, servidor, local(17, 14), 10, cpu_usage_pct=60.0)
    assert eventos == [] and alertas(db_session, servidor) == []

    # Lo peligroso lo siguen vigilando los límites fijos
    eventos, _ = evaluar_tras(db_session, servidor, local(17, 14, 10), 5, cpu_usage_pct=97.0)
    assert [(e.tipo, e.gravedad) for e in eventos] == [("nueva", "critico")]
    assert alertas(db_session, servidor)[0].tipo == "umbral"


def test_mientras_aprende_solo_valen_los_limites_fijos(db_session, servidor, notificaciones):
    historial(db_session, servidor, dias=[12, 13, 16])
    recalcular(db_session, servidor, ahora=local(17, 3))
    assert lineas(db_session, servidor)[3].estado == "aprendiendo"

    eventos, _ = evaluar_tras(db_session, servidor, local(17, 3), 10, cpu_usage_pct=60.0)
    assert eventos == []


def test_no_avisa_de_subidas_pequenas_aunque_sean_inusuales(db_session, servidor, notificaciones):
    historial(db_session, servidor, valor_cpu=lambda i: 2.0)
    recalcular(db_session, servidor, ahora=local(17, 3))

    # Del 2 % al 25 %: supera lo normal (hasta 12 %), pero no llega al mínimo del 30 %
    eventos, _ = evaluar_tras(db_session, servidor, local(17, 3), 10, cpu_usage_pct=25.0)
    assert eventos == []


def test_sin_umbrales_dinamicos_no_hay_anomalias(db_session, servidor, notificaciones):
    historial(db_session, servidor)
    recalcular(db_session, servidor, ahora=local(17, 3))
    servidor.anomalias_activas = False
    db_session.commit()

    eventos, _ = evaluar_tras(db_session, servidor, local(17, 3), 10, cpu_usage_pct=60.0)
    assert eventos == []


@pytest.mark.parametrize("sensibilidad, avisa", [("media", True), ("baja", False)])
def test_la_sensibilidad_baja_tolera_mas(db_session, servidor, notificaciones, sensibilidad, avisa):
    # Lo normal a esa hora: medias de 10 minutos entre el 10 y el 30 %
    historial(db_session, servidor, valor_cpu=lambda i: 10.0 + 4 * ((i // 10) % 6))
    recalcular(db_session, servidor, ahora=local(17, 3))
    servidor.sensibilidad = sensibilidad
    db_session.commit()
    linea = lineas(db_session, servidor)[3]
    assert limite_normal("cpu", linea.q50, linea.q95, "media") < 45.0 < limite_normal("cpu", linea.q50, linea.q95, "baja")

    eventos, _ = evaluar_tras(db_session, servidor, local(17, 3), 10, cpu_usage_pct=45.0)
    assert bool(eventos) == avisa


def test_recalcular_todas_solo_los_servidores_con_anomalias(db_session, servidor):
    otro = Servidor(nombre="OTRO", ip_direccion="10.0.0.2", token_auth="hash2", empresa_id=servidor.empresa_id,
                    anomalias_activas=False)
    db_session.add(otro)
    db_session.commit()
    ahora = ahora_utc()
    for srv in (servidor, otro):
        insertar(db_session, srv, ahora - timedelta(hours=1), 60)

    lineas_base.recalcular_todas(db_session)

    assert lineas(db_session, servidor) != {}
    assert lineas(db_session, otro) == {}


# -------------------------------------------------------------------
# API
# -------------------------------------------------------------------
def _bandas_listas(db, servidor_id, q05=8.0, q50=10.0, q95=12.0):
    """Las 48 franjas de CPU listas (para no depender de la hora a la que corre la prueba)."""
    for numero in range(48):
        db.add(LineaBase(servidor_id=servidor_id, metrica="cpu", franja=numero, q05=q05, q50=q50, q95=q95,
                         muestras=36, dias=6, estado="lista", calculada_en=ahora_utc()))
    db.commit()


def test_linea_base_del_servidor(api, db_session):
    token = api.crear_empresa("Empresa A", "admin@a.com")
    srv = api.crear_servidor(token)
    _bandas_listas(db_session, uuid.UUID(srv["id"]))

    r = api.client.get(f"/api/servidores/{srv['id']}/linea-base", headers=api.auth(token))

    assert r.status_code == 200, r.text
    datos = r.json()
    assert (datos["anomalias_activas"], datos["sensibilidad"]) == (True, "media")
    assert (datos["muestras_minimas"], datos["dias_minimos"]) == (30, 5)
    assert datos["franja_actual"] == franja(ahora_utc())
    [actual] = datos["actual"]
    assert (actual["metrica"], actual["estado"], actual["limite"]) == ("cpu", "lista", 22.0)
    resumen = {m["metrica"]: m for m in datos["resumen"]}
    assert resumen["cpu"]["lista"] == 48 and resumen["ram"]["lista"] == 0


def test_linea_base_de_otra_empresa_no_se_ve(api):
    token_a = api.crear_empresa("Empresa A", "admin@a.com")
    token_b = api.crear_empresa("Empresa B", "admin@b.com")
    srv = api.crear_servidor(token_a)
    r = api.client.get(f"/api/servidores/{srv['id']}/linea-base", headers=api.auth(token_b))
    assert r.status_code == 404


def test_la_serie_de_un_servidor_lleva_la_banda_de_lo_normal(api, db_session):
    token = api.crear_empresa("Empresa A", "admin@a.com")
    srv = api.crear_servidor(token)
    _bandas_listas(db_session, uuid.UUID(srv["id"]))
    servidor = db_session.get(Servidor, uuid.UUID(srv["id"]))
    insertar(db_session, servidor, ahora_utc() - timedelta(minutes=5), 4, cada=10)

    con_servidor = api.client.get(f"/api/metricas/serie?rango=15m&servidor_id={srv['id']}", headers=api.auth(token)).json()
    todos = api.client.get("/api/metricas/serie?rango=15m", headers=api.auth(token)).json()

    punto = con_servidor["puntos"][-1]
    assert (punto["banda_cpu_min"], punto["banda_cpu_max"]) == (8.0, 22.0)
    assert punto["banda_ram_min"] is None  # la RAM no tiene línea base
    assert todos["puntos"][-1]["banda_cpu_max"] is None  # agregando varios servidores no hay banda


def test_reglas_de_alerta_con_anomalias(api, db_session):
    token = api.crear_empresa("Empresa A", "admin@a.com")
    srv = api.crear_servidor(token)
    servidor = db_session.get(Servidor, uuid.UUID(srv["id"]))
    db_session.add(Alerta(servidor_id=servidor.id, clave="cpu", tipo="anomalia", gravedad="aviso", estado="activa",
                          mensaje="CPU inusual para la hora"))
    db_session.commit()
    reglas = {
        "umbral_cpu": 95, "umbral_ram": 95, "umbral_disco": 95, "umbral_red": 1000,
        "aviso_cpu": 80, "aviso_ram": 85, "aviso_disco": 85, "aviso_red": 300,
        "alerta_duracion_min": 5, "alerta_desconexion": True,
    }

    # Sin indicar las anomalías, se mantiene lo que había
    assert api.client.put(f"/api/servidores/{srv['id']}/reglas-alerta", json=reglas, headers=api.auth(token)).status_code == 200
    db_session.refresh(servidor)
    assert (servidor.anomalias_activas, servidor.sensibilidad) == (True, "media")

    r = api.client.put(f"/api/servidores/{srv['id']}/reglas-alerta", headers=api.auth(token),
                       json={**reglas, "anomalias_activas": False, "sensibilidad": "alta"})
    assert r.status_code == 200, r.text
    db_session.refresh(servidor)
    assert (servidor.anomalias_activas, servidor.sensibilidad) == (False, "alta")
    # Al desactivarlas se cierra la anomalía abierta
    [alerta] = db_session.query(Alerta).filter_by(servidor_id=servidor.id).all()
    assert (alerta.estado, alerta.resolucion) == ("resuelta", "sin_vigilancia")

    listado = api.client.get("/api/servidores/", headers=api.auth(token)).json()
    assert (listado[0]["anomalias_activas"], listado[0]["sensibilidad"]) == (False, "alta")

    r = api.client.put(f"/api/servidores/{srv['id']}/reglas-alerta", headers=api.auth(token),
                       json={**reglas, "sensibilidad": "extrema"})
    assert r.status_code == 422
