"""Acciones remotas sobre servicios vigilados: permisos, entrega al agente, resultado y caducidad."""
from datetime import timedelta

import pytest

from app.models.models import AccionServicio

TODAS = ["reiniciar", "parar", "arrancar"]


def servicio(nombre, origen="docker", estado="activo", acciones=TODAS):
    return {"origen": origen, "nombre": nombre, "estado": estado, "acciones": acciones}


def informar(api, token, *servicios):
    origenes = sorted({s["origen"] for s in servicios} | {"sistema"})
    r = api.client.post("/api/servicios/", json={"servicios": list(servicios), "origenes": origenes},
                        headers={"x-server-token": token})
    assert r.status_code == 200, r.text


def vigilar(api, token_admin, servidor_id, *refs):
    r = api.client.put(f"/api/servidores/{servidor_id}/servicios-vigilados",
                       json={"servicios": [{"origen": o, "nombre": n} for o, n in refs]}, headers=api.auth(token_admin))
    assert r.status_code == 200, r.text


def pedir(api, token, servidor_id, nombre="tienda/web", accion="reiniciar", origen="docker"):
    return api.client.post(f"/api/servidores/{servidor_id}/acciones",
                           json={"origen": origen, "nombre": nombre, "accion": accion}, headers=api.auth(token))


def ordenes(api, token_servidor):
    r = api.enviar_metrica(token_servidor)
    assert r.status_code == 201, r.text
    return r.json()["ordenes"]


def resultado(api, token_servidor, accion_id, estado="completada", texto="Reiniciado"):
    return api.client.post(f"/api/servicios/acciones/{accion_id}/resultado",
                           json={"estado": estado, "resultado": texto}, headers={"x-server-token": token_servidor})


def historial(api, token, servidor_id=None):
    params = {"servidor_id": servidor_id} if servidor_id else {}
    r = api.client.get("/api/servicios/acciones", params=params, headers=api.auth(token))
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def escenario(api):
    admin = api.crear_empresa("Empresa Acciones", "admin@acciones.com")
    srv = api.crear_servidor(admin, "SRV-ACCIONES")
    informar(api, srv["token_auth"], servicio("tienda/web"), servicio("tienda/db", acciones=[]),
             servicio("nginx", "sistema"))
    vigilar(api, admin, srv["id"], ("docker", "tienda/web"), ("docker", "tienda/db"))
    return admin, srv


def test_ciclo_completo_de_una_accion(api, escenario):
    admin, srv = escenario
    token = srv["token_auth"]
    # Los vigilados indican qué acciones admite el agente
    vigilados = {v["nombre"]: v for v in api.client.get("/api/servicios/vigilados", headers=api.auth(admin)).json()}
    assert vigilados["tienda/web"]["acciones"] == TODAS and vigilados["tienda/db"]["acciones"] == []

    r = pedir(api, admin, srv["id"])
    assert r.status_code == 201, r.text
    accion = r.json()
    assert accion["estado"] == "pendiente" and accion["usuario_email"] == "admin@acciones.com"
    assert accion["creada"].endswith("+00:00")

    # La orden viaja una sola vez en la respuesta del envío de métricas
    assert ordenes(api, token) == [{"id": accion["id"], "origen": "docker", "nombre": "tienda/web", "accion": "reiniciar"}]
    assert ordenes(api, token) == []
    assert historial(api, admin)[0]["estado"] == "enviada"

    r = resultado(api, token, accion["id"])
    assert r.status_code == 200, r.text
    final = historial(api, admin, srv["id"])[0]
    assert final["estado"] == "completada" and final["resultado"] == "Reiniciado" and final["terminada"]
    # Un segundo resultado ya no se acepta
    assert resultado(api, token, accion["id"], "fallida").status_code == 409


def test_solo_servicios_vigilados_y_acciones_anunciadas(api, escenario):
    admin, srv = escenario
    assert pedir(api, admin, srv["id"], "nginx", origen="sistema").status_code == 400  # no vigilado
    r = pedir(api, admin, srv["id"], "tienda/db")  # vigilado, pero el agente no anuncia acciones
    assert r.status_code == 400 and "--permitir-acciones" in r.json()["detail"]
    assert pedir(api, admin, srv["id"], accion="borrar").status_code == 422
    # Si el agente deja de anunciarla (p. ej. se reinicia sin --permitir-acciones), ya no se puede pedir
    informar(api, srv["token_auth"], servicio("tienda/web", acciones=["reiniciar"]), servicio("tienda/db", acciones=[]))
    assert pedir(api, admin, srv["id"], accion="parar").status_code == 400
    assert pedir(api, admin, srv["id"], accion="reiniciar").status_code == 201


def test_una_accion_en_curso_por_servicio_y_limite_por_servidor(api, escenario):
    admin, srv = escenario
    token = srv["token_auth"]
    assert pedir(api, admin, srv["id"]).status_code == 201
    assert pedir(api, admin, srv["id"], accion="parar").status_code == 409
    ordenes(api, token)  # enviada: sigue en curso
    assert pedir(api, admin, srv["id"], accion="parar").status_code == 409

    nombres = [f"app{i}" for i in range(6)]
    informar(api, token, servicio("tienda/web"), *[servicio(n) for n in nombres])
    vigilar(api, admin, srv["id"], ("docker", "tienda/web"), *[("docker", n) for n in nombres])
    for nombre in nombres[:4]:
        assert pedir(api, admin, srv["id"], nombre).status_code == 201
    assert pedir(api, admin, srv["id"], nombres[4]).status_code == 429


def test_permisos_y_aislamiento(api, escenario):
    admin, srv = escenario
    _, tecnico = api.crear_empleado(admin, "tecnico@acciones.com")
    assert pedir(api, tecnico, srv["id"]).status_code == 403
    otra = api.crear_empresa("Otra Acciones", "admin@otra-acciones.com")
    assert pedir(api, otra, srv["id"]).status_code == 404

    accion = pedir(api, admin, srv["id"]).json()
    assert historial(api, otra) == []
    assert api.client.get("/api/servicios/acciones", params={"servidor_id": srv["id"]}, headers=api.auth(otra)).status_code == 404
    # El técnico sin el servidor asignado tampoco ve el historial
    assert historial(api, tecnico) == []

    # El resultado solo lo puede enviar el agente del propio servidor
    otro_srv = api.crear_servidor(otra, "SRV-OTRA")
    ordenes(api, srv["token_auth"])
    assert resultado(api, otro_srv["token_auth"], accion["id"]).status_code == 404
    assert api.client.post(f"/api/servicios/acciones/{accion['id']}/resultado", json={"estado": "completada"},
                           headers={"x-server-token": "falso"}).status_code == 401
    assert resultado(api, srv["token_auth"], accion["id"], estado="pendiente").status_code == 422


def test_caducidad_de_las_acciones(api, escenario, db_session):
    admin, srv = escenario
    token = srv["token_auth"]
    pendiente = pedir(api, admin, srv["id"]).json()
    fila = db_session.get(AccionServicio, pendiente["id"])
    fila.creada -= timedelta(minutes=3)
    db_session.commit()
    # El agente estuvo desconectado: ya no se le entrega
    assert ordenes(api, token) == []
    caducada = historial(api, admin)[0]
    assert caducada["estado"] == "caducada" and "no la recogió" in caducada["resultado"]

    enviada = pedir(api, admin, srv["id"]).json()
    ordenes(api, token)
    fila = db_session.get(AccionServicio, enviada["id"])
    fila.enviada -= timedelta(minutes=11)
    db_session.commit()
    assert historial(api, admin)[0]["estado"] == "caducada"
    assert resultado(api, token, enviada["id"]).status_code == 409
    # Ya no cuenta como en curso: se puede pedir otra
    assert pedir(api, admin, srv["id"]).status_code == 201


def test_fallo_informado_por_el_agente(api, escenario):
    admin, srv = escenario
    accion = pedir(api, admin, srv["id"], accion="parar").json()
    ordenes(api, srv["token_auth"])
    resultado(api, srv["token_auth"], accion["id"], "fallida", "  sin permiso para usar Docker " + "x" * 600)
    final = historial(api, admin)[0]
    assert final["estado"] == "fallida" and final["resultado"].startswith("sin permiso") and len(final["resultado"]) == 500


def test_borrar_el_usuario_conserva_el_registro_y_borrar_el_servidor_lo_elimina(api, escenario, db_session):
    admin, srv = escenario
    id_admin2, admin2 = api.crear_empleado(admin, "admin2@acciones.com", rol="admin")
    accion = pedir(api, admin2, srv["id"]).json()
    assert api.client.delete(f"/api/usuarios/empleados/{id_admin2}", headers=api.auth(admin)).status_code == 200
    db_session.expire_all()
    registro = historial(api, admin)[0]
    assert registro["id"] == accion["id"] and registro["usuario_email"] == "admin2@acciones.com"

    assert api.client.delete(f"/api/servidores/{srv['id']}", headers=api.auth(admin)).status_code in (200, 204)
    db_session.expire_all()
    assert db_session.query(AccionServicio).count() == 0


def test_parar_desde_el_panel_no_genera_alerta_pero_una_caida_posterior_si(api, escenario):
    admin, srv = escenario
    token = srv["token_auth"]
    alertas = lambda: [a["mensaje"] for a in api.client.get("/api/alertas/?estado=todas", headers=api.auth(admin)).json()]

    accion = pedir(api, admin, srv["id"], accion="parar").json()
    ordenes(api, token)
    resultado(api, token, accion["id"], texto="docker stop: 1 contenedor")
    informar(api, token, servicio("tienda/web", estado="detenido"), servicio("tienda/db", acciones=[]))
    assert alertas() == []

    # Tras arrancarlo desde el panel, una caída sí avisa
    accion = pedir(api, admin, srv["id"], accion="arrancar").json()
    ordenes(api, token)
    resultado(api, token, accion["id"], texto="docker start: 1 contenedor")
    informar(api, token, servicio("tienda/web"), servicio("tienda/db", acciones=[]))
    informar(api, token, servicio("tienda/web", estado="fallido"), servicio("tienda/db", acciones=[]))
    assert alertas() == ["Servicio vigilado [docker] tienda/web ha fallado (antes: activo)"]
