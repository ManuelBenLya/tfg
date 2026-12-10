"""
Visibilidad de servidores por rol, regeneración del token del agente, reglas de alerta y
silencio, borrado en cascada, historial de alertas e informe PDF.
"""
import uuid

import pytest

from app.models.models import Alerta, MetricaHardware
from app.services.pdf_generator import _texto_pdf, generar_conclusion_simbolica


@pytest.fixture
def equipo(api):
    """Empresa con dos administradores y un técnico; el primer admin crea un servidor."""
    admin1 = api.crear_empresa("Empresa Equipo", "admin1@equipo.com")
    _, admin2 = api.crear_empleado(admin1, "admin2@equipo.com", rol="admin")
    tecnico_id, tecnico = api.crear_empleado(admin1, "tecnico@equipo.com")
    servidor = api.crear_servidor(admin1, "SRV-EQUIPO")
    return {"admin1": admin1, "admin2": admin2, "tecnico": tecnico, "tecnico_id": tecnico_id, "srv": servidor}


def test_un_segundo_admin_ve_los_servidores_creados_por_otro_admin(api, equipo):
    """Antes el listado solo mostraba los servidores asignados, también a los administradores."""
    api.enviar_metrica(equipo["srv"]["token_auth"])
    auth = api.auth(equipo["admin2"])

    nombres = [s["nombre"] for s in api.client.get("/api/servidores/", headers=auth).json()]
    assert nombres == ["SRV-EQUIPO"]
    assert api.client.get(f"/api/metricas/{equipo['srv']['id']}", headers=auth).status_code == 200
    assert api.client.get(f"/api/servidores/{equipo['srv']['id']}/reporte-pdf", headers=auth).status_code == 200


def test_tecnico_solo_ve_el_servidor_cuando_se_le_asigna(api, equipo):
    auth_tecnico = api.auth(equipo["tecnico"])
    assert api.client.get("/api/servidores/", headers=auth_tecnico).json() == []
    assert api.client.get(f"/api/metricas/{equipo['srv']['id']}", headers=auth_tecnico).status_code == 404

    r = api.client.put(
        f"/api/servidores/{equipo['srv']['id']}/asignar-usuarios",
        json={"usuario_ids": [equipo["tecnico_id"]]},
        headers=api.auth(equipo["admin1"]),
    )
    assert r.status_code == 200
    assert [s["nombre"] for s in api.client.get("/api/servidores/", headers=auth_tecnico).json()] == ["SRV-EQUIPO"]


def test_regenerar_token_invalida_el_anterior(api, equipo):
    srv = equipo["srv"]
    r = api.client.post(f"/api/servidores/{srv['id']}/regenerar-token", headers=api.auth(equipo["admin2"]))
    assert r.status_code == 200
    nuevo = r.json()["token_auth"]

    assert nuevo != srv["token_auth"]
    assert api.enviar_metrica(srv["token_auth"]).status_code == 401
    assert api.enviar_metrica(nuevo).status_code == 201


def test_regenerar_token_solo_admin_de_la_misma_empresa(api, equipo):
    ruta = f"/api/servidores/{equipo['srv']['id']}/regenerar-token"
    assert api.client.post(ruta, headers=api.auth(equipo["tecnico"])).status_code == 403

    ajeno = api.crear_empresa("Empresa Ajena", "admin@ajena.com")
    assert api.client.post(ruta, headers=api.auth(ajeno)).status_code == 404


@pytest.mark.parametrize("campo,valor", [("umbral_ram", 150), ("umbral_cpu", 0), ("umbral_disco", 101), ("umbral_red", -1)])
def test_umbrales_fuera_de_rango_se_rechazan(api, equipo, campo, valor):
    umbrales = {"umbral_cpu": 90, "umbral_ram": 90, "umbral_disco": 90, "umbral_red": 500, campo: valor}
    r = api.client.patch(
        f"/api/servidores/{equipo['srv']['id']}/umbrales", json=umbrales, headers=api.auth(equipo["admin1"])
    )
    assert r.status_code == 422


def test_servidor_nuevo_tiene_reglas_de_alerta_por_defecto(api, equipo):
    servidor = api.client.get("/api/servidores/", headers=api.auth(equipo["admin1"])).json()[0]
    limites = {m: (servidor[f"aviso_{m}"], servidor[f"umbral_{m}"]) for m in ("cpu", "ram", "disco", "red")}
    assert limites == {"cpu": (80.0, 95.0), "ram": (85.0, 95.0), "disco": (85.0, 95.0), "red": (300.0, 1000.0)}
    assert (servidor["alerta_duracion_min"], servidor["alerta_desconexion"], servidor["silenciado_hasta"]) == (5, True, None)


REGLAS = {
    "aviso_cpu": 70, "umbral_cpu": 90, "aviso_ram": 80, "umbral_ram": 92, "aviso_disco": 75, "umbral_disco": 90,
    "aviso_red": 200, "umbral_red": 800, "alerta_duracion_min": 10, "alerta_desconexion": False,
}


def test_reglas_de_alerta_se_guardan_y_se_devuelven(api, equipo):
    auth = api.auth(equipo["admin1"])
    r = api.client.put(f"/api/servidores/{equipo['srv']['id']}/reglas-alerta", json=REGLAS, headers=auth)
    assert r.status_code == 200

    servidor = api.client.get("/api/servidores/", headers=auth).json()[0]
    assert {campo: servidor[campo] for campo in REGLAS} == REGLAS


@pytest.mark.parametrize("cambio", [
    {"aviso_cpu": 95},  # aviso por encima del crítico
    {"alerta_duracion_min": 0},
    {"alerta_duracion_min": 61},
    {"aviso_red": 0},
])
def test_reglas_de_alerta_no_validas_se_rechazan(api, equipo, cambio):
    r = api.client.put(
        f"/api/servidores/{equipo['srv']['id']}/reglas-alerta", json={**REGLAS, **cambio}, headers=api.auth(equipo["admin1"])
    )
    assert r.status_code == 422


def test_un_tecnico_no_puede_cambiar_las_reglas_ni_silenciar(api, equipo):
    srv = equipo["srv"]["id"]
    api.client.put(f"/api/servidores/{srv}/asignar-usuarios", json={"usuario_ids": [equipo["tecnico_id"]]},
                   headers=api.auth(equipo["admin1"]))
    auth = api.auth(equipo["tecnico"])
    assert api.client.put(f"/api/servidores/{srv}/reglas-alerta", json=REGLAS, headers=auth).status_code == 403
    assert api.client.post(f"/api/servidores/{srv}/silenciar", json={"minutos": 60}, headers=auth).status_code == 403


def test_la_forma_anterior_de_cambiar_umbrales_baja_el_aviso_si_hace_falta(api, equipo):
    auth = api.auth(equipo["admin1"])
    umbrales = {"umbral_cpu": 60, "umbral_ram": 95, "umbral_disco": 95, "umbral_red": 1000}
    assert api.client.patch(f"/api/servidores/{equipo['srv']['id']}/umbrales", json=umbrales, headers=auth).status_code == 200

    servidor = api.client.get("/api/servidores/", headers=auth).json()[0]
    assert (servidor["aviso_cpu"], servidor["umbral_cpu"]) == (60.0, 60.0)
    assert (servidor["aviso_ram"], servidor["umbral_ram"]) == (85.0, 95.0)


def test_silenciar_y_quitar_el_silencio(api, equipo):
    auth = api.auth(equipo["admin1"])
    url = f"/api/servidores/{equipo['srv']['id']}/silenciar"

    r = api.client.post(url, json={"minutos": 240}, headers=auth)
    assert r.status_code == 200 and r.json()["mensaje"] == "Notificaciones silenciadas durante 4 h"
    hasta = r.json()["silenciado_hasta"]
    assert hasta.endswith("+00:00")
    assert api.client.get("/api/servidores/", headers=auth).json()[0]["silenciado_hasta"] == hasta

    r = api.client.post(url, json={"minutos": 0}, headers=auth)
    assert r.status_code == 200 and r.json()["silenciado_hasta"] is None
    assert api.client.get("/api/servidores/", headers=auth).json()[0]["silenciado_hasta"] is None
    assert api.client.post(url, json={"minutos": 8 * 24 * 60}, headers=auth).status_code == 422


def test_desactivar_la_alerta_de_desconexion_resuelve_la_activa(api, equipo, db_session):
    db_session.add(Alerta(servidor_id=uuid.UUID(equipo["srv"]["id"]), clave="conexion", tipo="conexion",
                          gravedad="critico", mensaje="El agente ha dejado de enviar datos"))
    db_session.commit()
    auth = api.auth(equipo["admin1"])

    api.client.put(f"/api/servidores/{equipo['srv']['id']}/reglas-alerta", json=REGLAS, headers=auth)
    [alerta] = api.client.get("/api/alertas/", headers=auth).json()
    assert (alerta["estado"], alerta["resolucion"]) == ("resuelta", "sin_vigilancia")


def test_borrar_servidor_borra_sus_metricas_en_cascada(api, equipo, db_session):
    api.enviar_metrica(equipo["srv"]["token_auth"])
    assert db_session.query(MetricaHardware).count() == 1

    r = api.client.delete(f"/api/servidores/{equipo['srv']['id']}", headers=api.auth(equipo["admin1"]))
    assert r.status_code == 200
    db_session.expire_all()
    assert db_session.query(MetricaHardware).count() == 0


# -------------------------------------------------------------------
# Alertas
# -------------------------------------------------------------------
def test_alertas_incluyen_el_nombre_del_servidor_y_las_resueltas_no_desaparecen(api, equipo):
    api.enviar_sostenida(equipo["srv"]["token_auth"], cpu_usage_pct=99.0, disk_usage_pct=99.0)
    auth = api.auth(equipo["admin1"])

    pendientes = api.client.get("/api/alertas/pendientes", headers=auth).json()
    assert len(pendientes) == 2
    assert {a["servidor_nombre"] for a in pendientes} == {"SRV-EQUIPO"}
    assert all(a["tiempo"].endswith("+00:00") for a in pendientes)

    assert api.client.patch(f"/api/alertas/{pendientes[0]['id']}/marcar-leida", headers=auth).status_code == 200

    def contar(estado):
        return len(api.client.get("/api/alertas/", params={"estado": estado}, headers=auth).json())

    assert (contar("todas"), contar("pendientes"), contar("resueltas")) == (2, 1, 1)


def test_tecnico_no_asignado_no_puede_resolver_alertas(api, equipo):
    api.enviar_sostenida(equipo["srv"]["token_auth"], cpu_usage_pct=99.0)
    alerta = api.client.get("/api/alertas/pendientes", headers=api.auth(equipo["admin1"])).json()[0]

    for accion in ("marcar-leida", "resolver", "reconocer"):
        r = api.client.patch(f"/api/alertas/{alerta['id']}/{accion}", headers=api.auth(equipo["tecnico"]))
        assert r.status_code == 403
    assert api.client.get("/api/alertas/", headers=api.auth(equipo["tecnico"])).json() == []


# -------------------------------------------------------------------
# Informe PDF
# -------------------------------------------------------------------
def test_pdf_con_emojis_en_el_nombre_no_falla(api, equipo):
    """FPDF solo admite Latin-1: un emoji en el nombre provocaba un error 500."""
    auth = api.auth(equipo["admin1"])
    srv = api.crear_servidor(equipo["admin1"], "Servidor 🚀 Producción")
    api.enviar_metrica(srv["token_auth"])

    r = api.client.get(f"/api/servidores/{srv['id']}/reporte-pdf", headers=auth)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF")
    assert 'filename="Reporte_Servidor___Producci_n.pdf"' in r.headers["content-disposition"]


def test_texto_pdf_sustituye_lo_que_no_es_latin1():
    assert _texto_pdf("Producción ñ") == "Producción ñ"
    assert _texto_pdf("Servidor 🚀") == "Servidor ?"


class _Servidor:
    umbral_cpu = 50.0
    umbral_ram = 90.0
    umbral_disco = 90.0
    umbral_red = 500.0


def test_diagnostico_usa_los_umbrales_del_servidor():
    """Antes los límites de CPU (85 %) y disco (90 %) estaban fijos en el código."""
    sano = {"cpu_avg": 30.0, "ram_pct_avg": 20.0, "disco_avg": 20.0, "red_avg": 10.0}
    assert "estable" in generar_conclusion_simbolica(sano, _Servidor())

    cpu_alta = dict(sano, cpu_avg=60.0)  # por debajo de 85 %, pero por encima del umbral de 50 %
    assert "procesador" in generar_conclusion_simbolica(cpu_alta, _Servidor())


def test_diagnostico_sin_datos():
    vacio = {"cpu_avg": None, "ram_pct_avg": None, "disco_avg": None, "red_avg": None}
    assert "No hay métricas" in generar_conclusion_simbolica(vacio, _Servidor())
