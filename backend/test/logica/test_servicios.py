"""Servicios del sistema: informe del agente, servicios vigilados y sus alertas."""
from datetime import timedelta

import pytest

from app.models.models import ServicioVigilado


def servicio(nombre, estado="activo", arranque="automatico", descripcion=None):
    return {"nombre": nombre, "estado": estado, "arranque": arranque, "descripcion": descripcion}


def informar(api, token_servidor, *servicios):
    return api.client.post("/api/servicios/", json={"servicios": list(servicios)}, headers={"x-server-token": token_servidor})


def vigilar(api, token_admin, servidor_id, *nombres):
    return api.client.put(
        f"/api/servidores/{servidor_id}/servicios-vigilados", json={"nombres": list(nombres)}, headers=api.auth(token_admin)
    )


def alertas(api, token):
    return api.client.get("/api/alertas/?estado=todas", headers=api.auth(token)).json()


@pytest.fixture
def escenario(api):
    admin = api.crear_empresa("Empresa Servicios", "admin@servicios.com")
    srv = api.crear_servidor(admin, "SRV-SERVICIOS")
    return admin, srv


def test_el_informe_del_agente_se_guarda_y_se_puede_consultar(api, escenario):
    admin, srv = escenario
    r = informar(api, srv["token_auth"], servicio("nginx", descripcion="Servidor web"), servicio("cron", "detenido", "manual"))
    assert r.status_code == 200, r.text

    datos = api.client.get(f"/api/servidores/{srv['id']}/servicios", headers=api.auth(admin)).json()
    assert datos["actualizado"].endswith("+00:00")
    assert [s["nombre"] for s in datos["disponibles"]] == ["cron", "nginx"]  # ordenados por nombre
    assert datos["disponibles"][1] == {
        "origen": "sistema", "nombre": "nginx", "descripcion": "Servidor web", "estado": "activo",
        "arranque": "automatico", "detalle": None, "acciones": [], "vigilado": False,
    }
    assert datos["vigilados"] == []


def test_sin_informe_la_lista_esta_vacia(api, escenario):
    admin, srv = escenario
    datos = api.client.get(f"/api/servidores/{srv['id']}/servicios", headers=api.auth(admin)).json()
    assert datos == {"actualizado": None, "disponibles": [], "vigilados": []}


def test_token_de_agente_invalido_y_estado_desconocido(api, escenario):
    _, srv = escenario
    assert informar(api, "token-falso", servicio("nginx")).status_code == 401
    assert informar(api, srv["token_auth"], servicio("nginx", estado="roto")).status_code == 422


def test_elegir_vigilados_toma_el_estado_del_ultimo_informe(api, escenario):
    admin, srv = escenario
    informar(api, srv["token_auth"], servicio("nginx"), servicio("redis", "detenido", "manual"))

    r = vigilar(api, admin, srv["id"], "redis", "nginx", "nginx", "  ")
    assert r.status_code == 200, r.text
    vigilados = r.json()["vigilados"]
    # Sin duplicados ni nombres vacíos, y primero el que tiene un problema
    assert [(v["nombre"], v["estado"]) for v in vigilados] == [("redis", "detenido"), ("nginx", "activo")]
    assert vigilados[0]["servidor_nombre"] == "SRV-SERVICIOS"
    disponibles = {s["nombre"]: s["vigilado"] for s in r.json()["disponibles"]}
    assert disponibles == {"nginx": True, "redis": True}
    # Elegir un servicio que ya está detenido no genera alerta: el administrador lo está viendo
    assert alertas(api, admin) == []


def test_alerta_cuando_un_vigilado_pasa_a_fallido_y_no_se_repite(api, escenario, notificaciones):
    admin, srv = escenario
    token = srv["token_auth"]
    informar(api, token, servicio("nginx"), servicio("postgresql"))
    vigilar(api, admin, srv["id"], "nginx", "postgresql")

    informar(api, token, servicio("nginx", "fallido"), servicio("postgresql"))
    lista = alertas(api, admin)
    assert len(lista) == 1
    assert lista[0]["mensaje"] == "Servicio vigilado nginx ha fallado (antes: activo)"
    assert lista[0]["servidor_nombre"] == "SRV-SERVICIOS"
    assert notificaciones and "nginx ha fallado" in notificaciones[-1][1]

    # Sigue fallando en los informes siguientes: ninguna alerta nueva
    informar(api, token, servicio("nginx", "fallido"), servicio("postgresql"))
    informar(api, token, servicio("nginx", "detenido"), servicio("postgresql"))
    assert len(alertas(api, admin)) == 1

    vigilado = api.client.get(f"/api/servicios/vigilados?servidor_id={srv['id']}", headers=api.auth(admin)).json()
    assert [(v["nombre"], v["estado"]) for v in vigilado] == [("nginx", "detenido"), ("postgresql", "activo")]
    assert vigilado[0]["cambio_estado"] is not None


def pasan_minutos(db_session, minutos):
    """Simula que el último cambio de estado de los vigilados fue hace `minutos`."""
    for vigilado in db_session.query(ServicioVigilado):
        vigilado.cambio_estado = vigilado.cambio_estado - timedelta(minutes=minutos)
    db_session.commit()


def test_un_servicio_que_se_reinicia_en_bucle_es_una_sola_alerta(api, escenario, db_session, notificaciones):
    admin, srv = escenario
    token = srv["token_auth"]
    informar(api, token, servicio("worker"))
    vigilar(api, admin, srv["id"], "worker")

    informar(api, token, servicio("worker", "fallido"))
    informar(api, token, servicio("worker"))
    informar(api, token, servicio("worker", "fallido"))
    informar(api, token, servicio("worker"))
    [alerta] = alertas(api, admin)
    assert (alerta["clave"], alerta["tipo"], alerta["gravedad"], alerta["estado"]) == (
        "servicio:sistema:worker", "servicio", "critico", "activa")
    assert len(notificaciones) == 1


def test_la_alerta_se_resuelve_cuando_el_servicio_lleva_dos_minutos_activo(api, escenario, db_session, notificaciones):
    admin, srv = escenario
    token = srv["token_auth"]
    informar(api, token, servicio("worker"))
    vigilar(api, admin, srv["id"], "worker")
    informar(api, token, servicio("worker", "fallido"))
    informar(api, token, servicio("worker"))

    pasan_minutos(db_session, 1)
    informar(api, token, servicio("worker"))
    assert alertas(api, admin)[0]["estado"] == "activa"

    pasan_minutos(db_session, 1)
    informar(api, token, servicio("worker"))
    [alerta] = alertas(api, admin)
    assert (alerta["estado"], alerta["resolucion"]) == ("resuelta", "automatica")
    assert notificaciones[-1][1].startswith("[RESUELTA] Servicio vigilado worker vuelve a estar activo (duró")

    # Una caída posterior es una alerta nueva
    informar(api, token, servicio("worker", "fallido"))
    assert [a["estado"] for a in alertas(api, admin)] == ["activa", "resuelta"]


def test_dejar_de_vigilar_un_servicio_resuelve_su_alerta(api, escenario):
    admin, srv = escenario
    token = srv["token_auth"]
    informar(api, token, servicio("worker"), servicio("cron"))
    vigilar(api, admin, srv["id"], "worker", "cron")
    informar(api, token, servicio("worker", "fallido"), servicio("cron"))

    vigilar(api, admin, srv["id"], "cron")
    [alerta] = alertas(api, admin)
    assert (alerta["estado"], alerta["resolucion"]) == ("resuelta", "sin_vigilancia")


def test_un_vigilado_que_desaparece_queda_como_no_encontrado(api, escenario):
    admin, srv = escenario
    token = srv["token_auth"]
    informar(api, token, servicio("backup"), servicio("nginx"))
    vigilar(api, admin, srv["id"], "backup")

    informar(api, token, servicio("nginx"))
    lista = alertas(api, admin)
    assert [a["mensaje"] for a in lista] == ["Servicio vigilado backup ya no existe en el servidor (antes: activo)"]
    vigilado = api.client.get("/api/servicios/vigilados", headers=api.auth(admin)).json()[0]
    assert vigilado["estado"] == "no_encontrado"


def test_vigilado_sin_datos_alerta_si_el_primer_informe_es_un_fallo(api, escenario):
    admin, srv = escenario
    # Se vigila antes de que el agente haya informado nunca: estado desconocido
    vigilar(api, admin, srv["id"], "nginx")
    assert api.client.get("/api/servicios/vigilados", headers=api.auth(admin)).json()[0]["estado"] is None

    informar(api, srv["token_auth"], servicio("nginx", "detenido"))
    assert [a["mensaje"] for a in alertas(api, admin)] == ["Servicio vigilado nginx se ha detenido"]


def test_nombres_con_comodines_no_confunden_el_control_de_repeticion(api, escenario):
    admin, srv = escenario
    token = srv["token_auth"]
    informar(api, token, servicio("a_b"), servicio("axb"))
    vigilar(api, admin, srv["id"], "a_b", "axb")

    informar(api, token, servicio("a_b", "fallido"), servicio("axb"))
    # "a_b" no debe tomarse como patrón LIKE que coincida con "axb"
    informar(api, token, servicio("a_b", "fallido"), servicio("axb", "fallido"))
    assert len(alertas(api, admin)) == 2


def test_quitar_un_vigilado_y_conservar_el_resto(api, escenario):
    admin, srv = escenario
    informar(api, srv["token_auth"], servicio("nginx"), servicio("cron"))
    vigilar(api, admin, srv["id"], "nginx", "cron")
    r = vigilar(api, admin, srv["id"], "cron")
    assert [v["nombre"] for v in r.json()["vigilados"]] == ["cron"]


def test_solo_los_administradores_eligen_vigilados(api, escenario):
    admin, srv = escenario
    tecnico_id, tecnico = api.crear_empleado(admin, "tecnico@servicios.com")
    api.client.put(f"/api/servidores/{srv['id']}/asignar-usuarios", json={"usuario_ids": [tecnico_id]}, headers=api.auth(admin))

    assert vigilar(api, tecnico, srv["id"], "nginx").status_code == 403
    # El técnico asignado sí puede consultarlos
    assert api.client.get(f"/api/servidores/{srv['id']}/servicios", headers=api.auth(tecnico)).status_code == 200


def test_aislamiento_entre_empresas_y_tecnicos_sin_asignar(api, escenario):
    admin, srv = escenario
    informar(api, srv["token_auth"], servicio("nginx"))
    vigilar(api, admin, srv["id"], "nginx")

    ajeno = api.crear_empresa("Otra Empresa", "admin@otra.com")
    assert api.client.get(f"/api/servidores/{srv['id']}/servicios", headers=api.auth(ajeno)).status_code == 404
    assert vigilar(api, ajeno, srv["id"], "nginx").status_code == 404
    assert api.client.get(f"/api/servicios/vigilados?servidor_id={srv['id']}", headers=api.auth(ajeno)).status_code == 404
    assert api.client.get("/api/servicios/vigilados", headers=api.auth(ajeno)).json() == []

    _, tecnico = api.crear_empleado(admin, "sinasignar@servicios.com")
    assert api.client.get("/api/servicios/vigilados", headers=api.auth(tecnico)).json() == []


def test_limites_de_validacion(api, escenario):
    admin, srv = escenario
    assert vigilar(api, admin, srv["id"], *[f"s{i}" for i in range(101)]).status_code == 422
    largo = "x" * 600
    r = informar(api, srv["token_auth"], servicio("nginx", descripcion=largo))
    assert r.status_code == 200
    datos = api.client.get(f"/api/servidores/{srv['id']}/servicios", headers=api.auth(admin)).json()
    assert len(datos["disponibles"][0]["descripcion"]) == 500


def test_borrar_el_servidor_borra_sus_vigilados(api, escenario, db_session):
    admin, srv = escenario
    vigilar(api, admin, srv["id"], "nginx")
    assert db_session.query(ServicioVigilado).count() == 1
    assert api.client.delete(f"/api/servidores/{srv['id']}", headers=api.auth(admin)).status_code == 200
    db_session.expire_all()
    assert db_session.query(ServicioVigilado).count() == 0
