"""
Pruebas del motor de alertas (app/services/motor_alertas.py) y del ciclo de vida de las
alertas (app/crud/alerta.py): se prueba el código real de la aplicación, no una copia de la
lógica dentro del test.
"""
import uuid
from datetime import timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.core.tiempo import a_utc, a_utc_sin_zona, ahora_utc
from app.crud import alerta as crud_alerta
from app.crud.alerta import EventoAlerta, texto_duracion
from app.models.models import Alerta, Empresa, MetricaHardware, Servidor, Usuario
from app.services import notificador
from app.services.motor_alertas import (
    Ventana, comprobar_conexiones, decidir, evaluar_alertas, mensaje_umbral, transicion,
)
from app.services.reglas_alerta import limites


# -------------------------------------------------------------------
# Decisión (funciones puras)
# -------------------------------------------------------------------
def ventana(lecturas=60, media=50.0, aviso=0.0, critico=0.0) -> Ventana:
    return Ventana(lecturas, media, aviso, critico)


@pytest.mark.parametrize("f_aviso, f_critico, esperado", [
    (1.0, 1.0, "critico"),
    (1.0, 0.9, "critico"),
    (1.0, 0.89, "aviso"),
    (0.9, 0.0, "aviso"),
    (0.5, 0.2, None),  # zona intermedia: se mantiene lo que haya
    (0.1, 0.0, "normal"),
    (0.0, 0.0, "normal"),
])
def test_decide_por_la_fraccion_de_lecturas_sobre_cada_limite(f_aviso, f_critico, esperado):
    assert decidir(ventana(aviso=f_aviso, critico=f_critico), cubierta=True) == esperado


def test_un_pico_suelto_no_basta_para_alertar():
    assert decidir(ventana(aviso=1 / 60, critico=1 / 60), cubierta=True) == "normal"


def test_sin_la_ventana_cubierta_o_con_pocas_lecturas_no_se_decide():
    assert decidir(ventana(aviso=1, critico=1), cubierta=False) is None
    assert decidir(ventana(lecturas=1, aviso=1, critico=1), cubierta=True) is None


def test_sin_datos_de_la_metrica_no_se_decide():
    assert decidir(Ventana(0, None, None, None), cubierta=True) is None


@pytest.mark.parametrize("activa, nivel, esperada", [
    (None, None, None),
    (None, "normal", None),
    (None, "aviso", "abrir"),
    (None, "critico", "abrir"),
    ("aviso", "critico", "escalar"),
    ("aviso", "aviso", "mantener"),
    ("critico", "aviso", "mantener"),  # la gravedad no baja
    ("critico", "critico", "mantener"),
    ("critico", "normal", "resolver"),
    ("aviso", None, None),
])
def test_transiciones_de_una_alerta(activa, nivel, esperada):
    assert transicion(activa, nivel) == esperada


def servidor_con(**reglas) -> Servidor:
    return Servidor(nombre="SRV", ip_direccion="10.0.0.1", token_auth=f"hash-{uuid.uuid4()}", **reglas)


def test_limites_por_defecto():
    servidor = servidor_con()
    assert limites(servidor, "cpu") == (80.0, 95.0)
    assert limites(servidor, "ram") == (85.0, 95.0)
    assert limites(servidor, "red") == (300.0, 1000.0)


def test_el_limite_de_aviso_nunca_supera_al_critico():
    assert limites(servidor_con(umbral_cpu=50.0, aviso_cpu=70.0), "cpu") == (50.0, 50.0)
    assert limites(servidor_con(umbral_cpu=50.0), "cpu") == (50.0, 50.0)


def test_un_limite_cero_es_valido_y_no_se_sustituye_por_el_valor_por_defecto():
    assert limites(servidor_con(umbral_red=0.0, aviso_red=0.0), "red") == (0.0, 0.0)


def test_mensajes_de_las_alertas_de_metricas():
    assert mensaje_umbral("cpu", "critico", 97.4, 95.0, 5) == "CPU al 97 % durante 5 min (límite crítico: 95 %)"
    assert (mensaje_umbral("red", "aviso", 1200.0, 300.0, 10)
            == "Latencia de red de 1200 ms durante 10 min (límite de aviso: 300 ms)")


@pytest.mark.parametrize("minutos, texto", [
    (0.5, "menos de 1 min"), (23, "23 min"), (60, "1 h"), (125, "2 h 5 min"), (48 * 60, "2 d"), (76 * 60, "3 d 4 h"),
])
def test_texto_de_duracion(minutos, texto):
    inicio = ahora_utc()
    assert texto_duracion(inicio, inicio + timedelta(minutes=minutos)) == texto


# -------------------------------------------------------------------
# Evaluación con lecturas guardadas
# -------------------------------------------------------------------
LECTURA_SANA = {
    "cpu_usage_pct": 10.0, "ram_usage_mb": 1000.0, "ram_total_mb": 8000.0, "disk_usage_pct": 20.0, "network_latency_ms": 15.0,
}


@pytest.fixture
def servidor(db_session):
    empresa = Empresa(nombre="Empresa Test")
    db_session.add(empresa)
    db_session.flush()
    # Reglas por defecto: aviso/crítico CPU 80/95, RAM 85/95, disco 85/95, latencia 300/1000; 5 min
    srv = Servidor(nombre="SRV", ip_direccion="10.0.0.1", token_auth="hash", empresa_id=empresa.id)
    db_session.add(srv)
    db_session.commit()
    return srv


class Escenario:
    """Inserta lecturas en orden (una cada 30 s) y evalúa las alertas al final de cada tramo."""

    def __init__(self, db, servidor):
        self.db = db
        self.servidor = servidor
        self.t = ahora_utc() - timedelta(hours=6)

    def durante(self, minutos: float, cada: int = 30, **valores) -> list[EventoAlerta]:
        for _ in range(max(1, int(minutos * 60 // cada))):
            self.t += timedelta(seconds=cada)
            self.db.add(MetricaHardware(servidor_id=self.servidor.id, tiempo=a_utc_sin_zona(self.t), **{**LECTURA_SANA, **valores}))
        self.db.commit()
        return evaluar_alertas(self.db, self.servidor.id, ahora=self.t)

    def alertas(self) -> list[Alerta]:
        return self.db.query(Alerta).filter(Alerta.servidor_id == self.servidor.id).order_by(Alerta.id).all()


@pytest.fixture
def escenario(db_session, servidor) -> Escenario:
    return Escenario(db_session, servidor)


def test_lecturas_normales_no_generan_alertas(escenario, notificaciones):
    assert escenario.durante(10) == []
    assert escenario.alertas() == [] and notificaciones == []


def test_un_pico_suelto_no_genera_alerta(escenario, notificaciones):
    escenario.durante(5)
    assert escenario.durante(0.5, cpu_usage_pct=99) == []
    assert escenario.alertas() == []


def test_un_problema_sostenido_abre_una_alerta_y_notifica_una_vez(escenario, notificaciones):
    eventos = escenario.durante(5, cpu_usage_pct=97)

    assert [(e.tipo, e.gravedad) for e in eventos] == [("nueva", "critico")]
    [alerta] = escenario.alertas()
    assert (alerta.clave, alerta.tipo, alerta.gravedad, alerta.estado) == ("cpu", "umbral", "critico", "activa")
    assert alerta.limite == 95.0 and alerta.valor == pytest.approx(97.0)
    assert alerta.mensaje == "CPU al 97 % durante 5 min (límite crítico: 95 %)"
    # Empezó al principio de la ventana, no al confirmarse
    assert escenario.t - a_utc(alerta.tiempo) == timedelta(minutes=5)
    assert len(notificaciones) == 1 and notificaciones[0][1].startswith("[CRÍTICO] CPU al 97 %")


def test_mientras_dura_el_problema_no_se_repite(escenario, notificaciones):
    escenario.durante(5, cpu_usage_pct=97)
    assert escenario.durante(30, cpu_usage_pct=97) == []

    [alerta] = escenario.alertas()
    assert a_utc(alerta.ultima_vez) == escenario.t
    assert len(notificaciones) == 1


def test_un_aviso_que_empeora_sube_a_critico_en_la_misma_alerta(escenario, notificaciones):
    assert [e.gravedad for e in escenario.durante(5, cpu_usage_pct=85)] == ["aviso"]
    eventos = escenario.durante(5, cpu_usage_pct=97)

    assert [(e.tipo, e.gravedad) for e in eventos] == [("escalada", "critico")]
    [alerta] = escenario.alertas()
    assert alerta.gravedad == "critico" and alerta.limite == 95.0
    assert "sube de aviso a crítico" in notificaciones[1][1]


def test_la_gravedad_no_baja_de_critico_a_aviso(escenario):
    escenario.durante(5, cpu_usage_pct=97)
    assert escenario.durante(5, cpu_usage_pct=85) == []
    assert escenario.alertas()[0].gravedad == "critico"


def test_se_resuelve_sola_cuando_vuelve_a_la_normalidad(escenario, notificaciones):
    escenario.durante(5, cpu_usage_pct=97)
    eventos = escenario.durante(5, cpu_usage_pct=10)

    assert [e.tipo for e in eventos] == ["resuelta"]
    [alerta] = escenario.alertas()
    assert (alerta.estado, alerta.resolucion) == ("resuelta", "automatica")
    assert a_utc(alerta.resuelta_en) == escenario.t
    assert notificaciones[1][1] == "[RESUELTA] CPU vuelve a la normalidad (duró 10 min)"


def test_en_la_zona_intermedia_no_se_resuelve(escenario):
    """Histéresis: con media ventana por encima y media por debajo, la alerta sigue abierta."""
    escenario.durante(5, cpu_usage_pct=97)
    assert escenario.durante(2.5, cpu_usage_pct=10) == []
    assert escenario.alertas()[0].estado == "activa"
    assert [e.tipo for e in escenario.durante(5, cpu_usage_pct=10)] == ["resuelta"]


def test_cada_metrica_tiene_su_alerta_y_se_notifican_juntas(escenario, notificaciones):
    escenario.durante(5, cpu_usage_pct=97, disk_usage_pct=90)

    assert {(a.clave, a.gravedad) for a in escenario.alertas()} == {("cpu", "critico"), ("disco", "aviso")}
    assert len(notificaciones) == 1 and len(notificaciones[0][2]) == 2


@pytest.mark.parametrize("ram_total, gravedad", [(7368.0, "critico"), (8000.0, "aviso")])
def test_la_ram_se_evalua_en_porcentaje_del_total(escenario, ram_total, gravedad):
    # 7.000 MB son el 95 % de 7.368 MB pero el 87,5 % de 8 GB
    escenario.durante(5, ram_usage_mb=7000.0, ram_total_mb=ram_total)
    [alerta] = escenario.alertas()
    assert (alerta.clave, alerta.gravedad) == ("ram", gravedad)


def test_sin_ram_total_no_se_evalua_la_ram(escenario):
    """Agentes antiguos no envían la RAM total: no se puede calcular el % y no se alerta."""
    assert escenario.durante(5, ram_usage_mb=999999.0, ram_total_mb=None) == []


def test_latencia_nula_no_genera_alerta(escenario, servidor, db_session):
    """Si el ping falla el agente envía None: no es una latencia de 0 ms ni una alerta."""
    servidor.umbral_red = servidor.aviso_red = 0.0
    db_session.commit()
    assert escenario.durante(5, network_latency_ms=None) == []


def test_sin_la_ventana_cubierta_no_se_alerta(escenario):
    """Con 2 minutos de datos no se puede saber si el problema dura los 5 que pide la regla."""
    assert escenario.durante(2, cpu_usage_pct=97) == []


def test_la_duracion_es_configurable(escenario, servidor, db_session):
    servidor.alerta_duracion_min = 1
    db_session.commit()
    escenario.durante(1, cada=5, cpu_usage_pct=97)
    assert escenario.alertas()[0].mensaje == "CPU al 97 % durante 1 min (límite crítico: 95 %)"


def test_resuelta_a_mano_no_se_reabre_hasta_cumplirse_otra_ventana_entera(escenario, db_session):
    escenario.durante(5, cpu_usage_pct=97)
    crud_alerta.resolver(escenario.alertas()[0], texto="", resolucion="manual", ahora=escenario.t)
    db_session.commit()

    assert escenario.durante(1, cpu_usage_pct=97) == []
    assert [e.tipo for e in escenario.durante(5, cpu_usage_pct=97)] == ["nueva"]
    assert [a.estado for a in escenario.alertas()] == ["resuelta", "activa"]


def test_la_base_de_datos_impide_dos_alertas_activas_del_mismo_problema(db_session, servidor):
    datos = dict(servidor_id=servidor.id, clave="cpu", tipo="umbral", gravedad="aviso", mensaje="x")
    db_session.add_all([Alerta(**datos, estado="resuelta"), Alerta(**datos, estado="activa")])
    db_session.commit()  # una resuelta y una activa: válido

    db_session.add(Alerta(**datos, estado="activa"))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_con_el_servidor_silenciado_la_alerta_se_registra_marcada(escenario, servidor, db_session):
    servidor.silenciado_hasta = escenario.t + timedelta(hours=1)
    db_session.commit()
    escenario.durante(5, cpu_usage_pct=97)
    assert escenario.alertas()[0].silenciada is True


def test_servidor_inexistente_no_falla(db_session, notificaciones):
    assert evaluar_alertas(db_session, uuid.uuid4()) == []
    assert notificaciones == []


# -------------------------------------------------------------------
# Desconexión del agente
# -------------------------------------------------------------------
def test_un_agente_que_deja_de_enviar_datos_abre_una_alerta_una_sola_vez(escenario, db_session, notificaciones):
    escenario.durante(5)
    ultima = escenario.t

    assert comprobar_conexiones(db_session, ahora=ultima + timedelta(minutes=3)) == 1
    assert comprobar_conexiones(db_session, ahora=ultima + timedelta(minutes=10)) == 0

    [alerta] = escenario.alertas()
    assert (alerta.clave, alerta.tipo, alerta.gravedad) == ("conexion", "conexion", "critico")
    assert a_utc(alerta.tiempo) == ultima
    assert notificaciones[0][1] == "[CRÍTICO] El agente ha dejado de enviar datos (último dato hace 3 min)"


def test_la_alerta_de_conexion_se_resuelve_con_la_siguiente_lectura(escenario, db_session, notificaciones):
    escenario.durante(5)
    comprobar_conexiones(db_session, ahora=escenario.t + timedelta(minutes=12))
    escenario.t += timedelta(minutes=12)

    eventos = escenario.durante(0.5)
    assert [e.texto for e in eventos] == ["El agente vuelve a enviar datos (duró 12 min)"]
    assert escenario.alertas()[0].estado == "resuelta"


def test_resuelta_a_mano_no_se_reabre_hasta_el_siguiente_corte(escenario, db_session):
    escenario.durante(5)
    comprobar_conexiones(db_session, ahora=escenario.t + timedelta(minutes=3))
    crud_alerta.resolver(escenario.alertas()[0], texto="", resolucion="manual")
    db_session.commit()
    assert comprobar_conexiones(db_session, ahora=escenario.t + timedelta(minutes=5)) == 0

    # El agente vuelve y se corta otra vez: alerta nueva
    escenario.t += timedelta(minutes=6)
    escenario.durante(1)
    assert comprobar_conexiones(db_session, ahora=escenario.t + timedelta(minutes=3)) == 1
    assert len(escenario.alertas()) == 2


def test_sin_lecturas_recientes_pero_dentro_del_margen_no_alerta(escenario, db_session):
    escenario.durante(5)
    assert comprobar_conexiones(db_session, ahora=escenario.t + timedelta(minutes=1)) == 0


def test_servidor_sin_lecturas_o_con_la_alerta_desactivada_no_alerta(escenario, servidor, db_session):
    assert comprobar_conexiones(db_session) == 0  # nunca ha enviado datos

    escenario.durante(5)
    servidor.alerta_desconexion = False
    db_session.commit()
    assert comprobar_conexiones(db_session, ahora=escenario.t + timedelta(hours=1)) == 0


# -------------------------------------------------------------------
# Notificaciones
# -------------------------------------------------------------------
@pytest.fixture
def correos(monkeypatch, db_session, servidor):
    db_session.add(Usuario(empresa_id=servidor.empresa_id, email="admin@test.com", password_hash="x", rol="admin"))
    db_session.commit()
    enviados = []
    monkeypatch.setattr(notificador, "enviar_email", lambda empresa, para, asunto, cuerpo: enviados.append((para, asunto, cuerpo)))
    return enviados


def test_la_notificacion_agrupa_los_eventos_y_titula_con_el_mas_grave(db_session, servidor, correos):
    notificador.enviar_notificaciones_alerta(db_session, servidor, [
        EventoAlerta("resuelta", "aviso", "RAM vuelve a la normalidad (duró 8 min)"),
        EventoAlerta("nueva", "critico", "CPU al 97 % durante 5 min (límite crítico: 95 %)"),
    ])

    [(para, asunto, cuerpo)] = correos
    assert para == "admin@test.com" and asunto == "[CRÍTICO] SMI: SRV"
    assert "[RESUELTA] RAM vuelve a la normalidad" in cuerpo and "[CRÍTICO] CPU al 97 %" in cuerpo


def test_solo_resueltas_se_notifica_como_recuperacion(db_session, servidor, correos):
    notificador.enviar_notificaciones_alerta(db_session, servidor, [EventoAlerta("resuelta", "critico", "CPU vuelve")])
    assert correos[0][1] == "[RESUELTA] SMI: SRV"


def test_un_servidor_silenciado_no_notifica_hasta_que_acaba_el_silencio(db_session, servidor, correos):
    evento = EventoAlerta("nueva", "aviso", "Disco al 90 %")
    servidor.silenciado_hasta = ahora_utc() + timedelta(hours=1)
    notificador.enviar_notificaciones_alerta(db_session, servidor, [evento])
    assert correos == []

    servidor.silenciado_hasta = ahora_utc() - timedelta(minutes=1)
    notificador.enviar_notificaciones_alerta(db_session, servidor, [evento])
    assert [asunto for _, asunto, _ in correos] == ["[AVISO] SMI: SRV"]


# -------------------------------------------------------------------
# Integración: el agente envía métricas y se gestionan las alertas por la API
# -------------------------------------------------------------------
@pytest.fixture
def con_alerta(api):
    token = api.crear_empresa("Empresa A", "admin@a.com")
    srv = api.crear_servidor(token)
    api.enviar_sostenida(srv["token_auth"], cpu_usage_pct=99, network_latency_ms=1500)
    return token, srv


def test_metricas_sostenidas_del_agente_abren_alertas(api, con_alerta):
    token, srv = con_alerta
    alertas = api.client.get("/api/alertas/pendientes", headers=api.auth(token)).json()

    assert {(a["clave"], a["gravedad"], a["estado"]) for a in alertas} == {("cpu", "critico", "activa"), ("red", "critico", "activa")}
    assert all(a["servidor_nombre"] == "SRV-01" and a["tipo"] == "umbral" for a in alertas)
    assert alertas[0]["tiempo"].endswith("+00:00")


def test_una_lectura_alta_suelta_del_agente_no_alerta(api):
    token = api.crear_empresa("Empresa A", "admin@a.com")
    srv = api.crear_servidor(token)
    assert api.enviar_metrica(srv["token_auth"], cpu_usage_pct=99).status_code == 201
    assert api.client.get("/api/alertas/pendientes", headers=api.auth(token)).json() == []


def test_reconocer_y_resolver_una_alerta(api, con_alerta):
    token, _ = con_alerta
    auth = api.auth(token)
    alerta = api.client.get("/api/alertas/?estado=activas", headers=auth).json()[0]

    r = api.client.patch(f"/api/alertas/{alerta['id']}/reconocer", headers=auth)
    assert r.status_code == 200
    assert (r.json()["estado"], r.json()["reconocida_por"]) == ("activa", "admin@a.com")

    r = api.client.patch(f"/api/alertas/{alerta['id']}/resolver", headers=auth)
    assert (r.json()["estado"], r.json()["resolucion"]) == ("resuelta", "manual")
    assert r.json()["resuelta_en"] is not None

    assert len(api.client.get("/api/alertas/?estado=activas", headers=auth).json()) == 1
    assert len(api.client.get("/api/alertas/?estado=resueltas", headers=auth).json()) == 1
    assert api.client.patch(f"/api/alertas/{alerta['id']}/reconocer", headers=auth).status_code == 409


def test_marcar_leida_y_pendientes_siguen_funcionando(api, con_alerta):
    """Nombres anteriores de /resolver y del estado "activas"."""
    token, _ = con_alerta
    auth = api.auth(token)
    pendientes = api.client.get("/api/alertas/?estado=pendientes", headers=auth).json()
    assert len(pendientes) == 2

    r = api.client.patch(f"/api/alertas/{pendientes[0]['id']}/marcar-leida", headers=auth)
    assert r.status_code == 200 and r.json()["estado"] == "resuelta"
    assert len(api.client.get("/api/alertas/pendientes", headers=auth).json()) == 1


def test_las_activas_salen_primero_las_criticas(api, db_session):
    token = api.crear_empresa("Empresa A", "admin@a.com")
    srv = api.crear_servidor(token)
    ahora = ahora_utc()
    servidor_id = uuid.UUID(srv["id"])
    db_session.add_all([
        Alerta(servidor_id=servidor_id, clave="cpu", tipo="umbral", gravedad="critico", mensaje="antigua", tiempo=ahora - timedelta(hours=1)),
        Alerta(servidor_id=servidor_id, clave="disco", tipo="umbral", gravedad="aviso", mensaje="reciente", tiempo=ahora),
    ])
    db_session.commit()
    activas = api.client.get("/api/alertas/?estado=activas", headers=api.auth(token)).json()
    assert [a["mensaje"] for a in activas] == ["antigua", "reciente"]
