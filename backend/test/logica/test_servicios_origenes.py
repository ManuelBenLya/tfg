"""Servicios con origen (sistema, Docker, Kubernetes, HTTP), estado degradado y comprobaciones HTTP."""
import pytest

from app.models.models import ServicioVigilado


def servicio(nombre, estado="activo", origen="sistema", **extra):
    return {"origen": origen, "nombre": nombre, "estado": estado, **extra}


def informar(api, token, *servicios, origenes=None):
    cuerpo = {"servicios": list(servicios)}
    if origenes is not None:
        cuerpo["origenes"] = origenes
    return api.client.post("/api/servicios/", json=cuerpo, headers={"x-server-token": token})


def vigilar(api, token_admin, servidor_id, *refs):
    servicios = [{"origen": origen, "nombre": nombre} for origen, nombre in refs]
    return api.client.put(
        f"/api/servidores/{servidor_id}/servicios-vigilados", json={"servicios": servicios}, headers=api.auth(token_admin)
    )


def vigilados(api, token, servidor_id):
    return api.client.get(f"/api/servicios/vigilados?servidor_id={servidor_id}", headers=api.auth(token)).json()


def mensajes(api, token):
    return [a["mensaje"] for a in api.client.get("/api/alertas/?estado=todas", headers=api.auth(token)).json()]


def crear_comprobacion(api, token, servidor_id, **datos):
    cuerpo = {"nombre": "web", "url": "http://localhost:8080/health", **datos}
    return api.client.post(f"/api/servidores/{servidor_id}/comprobaciones", json=cuerpo, headers=api.auth(token))


@pytest.fixture
def escenario(api):
    admin = api.crear_empresa("Empresa Origenes", "admin@origenes.com")
    srv = api.crear_servidor(admin, "SRV-ORIGENES")
    return admin, srv


TODOS = ["sistema", "docker", "kubernetes", "http"]


def test_mismo_nombre_en_origenes_distintos_son_servicios_distintos(api, escenario):
    admin, srv = escenario
    r = informar(
        api, srv["token_auth"],
        servicio("nginx"),
        servicio("nginx", origen="docker", detalle={"imagen": "nginx:1.27", "reinicios": 0}, acciones=["reiniciar", "reiniciar"]),
        servicio("tienda/deployment/web", "degradado", "kubernetes", detalle={"listas": 2, "deseadas": 3}),
        origenes=TODOS,
    )
    assert r.status_code == 200, r.text

    datos = api.client.get(f"/api/servidores/{srv['id']}/servicios", headers=api.auth(admin)).json()
    claves = [(s["origen"], s["nombre"]) for s in datos["disponibles"]]
    assert claves == [("docker", "nginx"), ("kubernetes", "tienda/deployment/web"), ("sistema", "nginx")]
    docker = datos["disponibles"][0]
    assert docker["detalle"] == {"imagen": "nginx:1.27", "reinicios": 0}
    assert docker["acciones"] == ["reiniciar"]  # sin repetidas

    assert vigilar(api, admin, srv["id"], ("docker", "nginx"), ("kubernetes", "tienda/deployment/web")).status_code == 200
    lista = vigilados(api, admin, srv["id"])
    # Primero el que tiene problemas; cada uno con su origen y su detalle
    assert [(v["origen"], v["nombre"], v["estado"]) for v in lista] == [
        ("kubernetes", "tienda/deployment/web", "degradado"), ("docker", "nginx", "activo"),
    ]
    assert lista[0]["detalle"] == {"listas": 2, "deseadas": 3}


def test_el_detalle_se_limpia_en_lugar_de_rechazar_el_informe(api, escenario):
    admin, srv = escenario
    detalle = {"imagen": "x" * 500, "anidado": {"no": "vale"}, "lista": [1, 2], "latencia": 12.3456, "": 1, **{f"c{i}": i for i in range(20)}}
    assert informar(api, srv["token_auth"], servicio("app", origen="docker", detalle=detalle), origenes=["docker"]).status_code == 200
    guardado = api.client.get(f"/api/servidores/{srv['id']}/servicios", headers=api.auth(admin)).json()["disponibles"][0]["detalle"]
    assert len(guardado["imagen"]) == 200
    assert guardado["latencia"] == 12.35
    assert "anidado" not in guardado and "lista" not in guardado and "" not in guardado
    assert len(guardado) <= 12


def test_origen_o_accion_desconocidos_se_rechazan(api, escenario):
    _, srv = escenario
    assert informar(api, srv["token_auth"], servicio("x", origen="podman")).status_code == 422
    assert informar(api, srv["token_auth"], servicio("x", acciones=["borrar"])).status_code == 422


def test_degradado_es_un_aviso_que_sube_a_critico_si_el_servicio_cae(api, escenario, notificaciones):
    admin, srv = escenario
    token = srv["token_auth"]
    informar(api, token, servicio("tienda/web", origen="docker"), origenes=["docker"])
    vigilar(api, admin, srv["id"], ("docker", "tienda/web"))

    informar(api, token, servicio("tienda/web", "degradado", "docker"), origenes=["docker"])
    alerta = api.client.get("/api/alertas/", headers=api.auth(admin)).json()[0]
    assert (alerta["clave"], alerta["gravedad"]) == ("servicio:docker:tienda/web", "aviso")
    assert alerta["mensaje"] == "Servicio vigilado [docker] tienda/web está degradado (antes: activo)"

    informar(api, token, servicio("tienda/web", "fallido", "docker"), origenes=["docker"])
    [alerta] = api.client.get("/api/alertas/", headers=api.auth(admin)).json()
    assert alerta["gravedad"] == "critico"
    assert alerta["mensaje"] == "Servicio vigilado [docker] tienda/web ha fallado (antes: degradado)"
    assert "[CRÍTICO]" in notificaciones[1][1] and "sube de aviso a crítico" in notificaciones[1][1]

    # De fallido a degradado mejora: no avisa ni baja de gravedad
    informar(api, token, servicio("tienda/web", "degradado", "docker"), origenes=["docker"])
    assert api.client.get("/api/alertas/", headers=api.auth(admin)).json()[0]["gravedad"] == "critico"
    assert len(notificaciones) == 2


def test_un_origen_que_no_se_pudo_leer_conserva_su_estado(api, escenario):
    admin, srv = escenario
    token = srv["token_auth"]
    informar(api, token, servicio("cron"), servicio("db", origen="docker"), origenes=["sistema", "docker"])
    vigilar(api, admin, srv["id"], ("sistema", "cron"), ("docker", "db"))

    # Este minuto el agente no pudo leer Docker (p. ej. sin permisos): solo informa del sistema
    informar(api, token, servicio("cron", "detenido"), origenes=["sistema"])
    estados = {(v["origen"], v["nombre"]): v["estado"] for v in vigilados(api, admin, srv["id"])}
    assert estados == {("sistema", "cron"): "detenido", ("docker", "db"): "activo"}
    # La foto mantiene los contenedores del informe anterior
    disponibles = api.client.get(f"/api/servidores/{srv['id']}/servicios", headers=api.auth(admin)).json()["disponibles"]
    assert ("docker", "db") in [(s["origen"], s["nombre"]) for s in disponibles]
    assert mensajes(api, admin) == ["Servicio vigilado cron se ha detenido (antes: activo)"]

    # Cuando vuelve a leer Docker y el contenedor ya no está, sí pasa a no encontrado
    informar(api, token, servicio("cron"), origenes=["sistema", "docker"])
    estados = {(v["origen"], v["nombre"]): v["estado"] for v in vigilados(api, admin, srv["id"])}
    assert estados[("docker", "db")] == "no_encontrado"


def test_un_agente_antiguo_solo_afecta_a_los_servicios_del_sistema(api, escenario):
    admin, srv = escenario
    token = srv["token_auth"]
    informar(api, token, servicio("ssh"), servicio("web", origen="docker"), origenes=["sistema", "docker"])
    vigilar(api, admin, srv["id"], ("sistema", "ssh"), ("docker", "web"))
    # Formato 1.2: sin origen ni lista de orígenes
    r = api.client.post("/api/servicios/", json={"servicios": [{"nombre": "ssh", "estado": "activo"}]},
                        headers={"x-server-token": token})
    assert r.status_code == 200
    estados = {(v["origen"], v["nombre"]): v["estado"] for v in vigilados(api, admin, srv["id"])}
    assert estados == {("sistema", "ssh"): "activo", ("docker", "web"): "activo"}


def test_formato_anterior_de_vigilados_sigue_funcionando(api, escenario):
    admin, srv = escenario
    informar(api, srv["token_auth"], servicio("nginx"))
    r = api.client.put(f"/api/servidores/{srv['id']}/servicios-vigilados", json={"nombres": ["nginx", " nginx "]},
                       headers=api.auth(admin))
    assert r.status_code == 200
    assert [(v["origen"], v["nombre"]) for v in r.json()["vigilados"]] == [("sistema", "nginx")]


# -------------------------------------------------------------------
# Comprobaciones HTTP
# -------------------------------------------------------------------

def test_crear_una_comprobacion_la_vigila_y_se_entrega_al_agente(api, escenario):
    admin, srv = escenario
    r = crear_comprobacion(api, admin, srv["id"], codigo_esperado=200, latencia_max_ms=500)
    assert r.status_code == 201, r.text
    assert r.json()["url"] == "http://localhost:8080/health"
    assert [(v["origen"], v["nombre"], v["estado"]) for v in vigilados(api, admin, srv["id"])] == [("http", "web", None)]

    respuesta = informar(api, srv["token_auth"], servicio("cron")).json()
    assert respuesta["comprobaciones"] == [
        {"nombre": "web", "url": "http://localhost:8080/health", "codigo_esperado": 200, "latencia_max_ms": 500}
    ]


def test_resultado_de_la_comprobacion_y_alerta_si_falla(api, escenario):
    admin, srv = escenario
    token = srv["token_auth"]
    crear_comprobacion(api, admin, srv["id"])
    informar(api, token, servicio("web", origen="http", detalle={"codigo": 200, "latencia_ms": 35}), origenes=["http"])
    informar(api, token, servicio("web", "fallido", "http", detalle={"error": "Conexión rehusada"}), origenes=["http"])
    assert mensajes(api, admin) == ["Servicio vigilado [http] web ha fallado (antes: activo)"]
    vigilado = vigilados(api, admin, srv["id"])[0]
    assert vigilado["detalle"] == {"error": "Conexión rehusada"}

    # Un agente que todavía no ha recibido la comprobación no la deja como "no encontrada"
    informar(api, token, servicio("cron"), origenes=["sistema", "http"])
    assert vigilados(api, admin, srv["id"])[0]["estado"] == "fallido"


def test_elegir_vigilados_no_quita_las_comprobaciones(api, escenario):
    admin, srv = escenario
    crear_comprobacion(api, admin, srv["id"])
    informar(api, srv["token_auth"], servicio("cron"))
    r = vigilar(api, admin, srv["id"], ("sistema", "cron"))
    assert sorted((v["origen"], v["nombre"]) for v in r.json()["vigilados"]) == [("http", "web"), ("sistema", "cron")]


def test_renombrar_y_borrar_una_comprobacion(api, escenario, db_session):
    admin, srv = escenario
    cid = crear_comprobacion(api, admin, srv["id"]).json()["id"]
    r = api.client.put(f"/api/servidores/{srv['id']}/comprobaciones/{cid}",
                       json={"nombre": "api", "url": "https://localhost/estado"}, headers=api.auth(admin))
    assert r.status_code == 200, r.text
    assert [v["nombre"] for v in vigilados(api, admin, srv["id"])] == ["api"]

    informar(api, srv["token_auth"], servicio("api", origen="http"), origenes=["http"])
    informar(api, srv["token_auth"], servicio("api", "fallido", "http"), origenes=["http"])
    assert api.client.delete(f"/api/servidores/{srv['id']}/comprobaciones/{cid}", headers=api.auth(admin)).status_code == 204
    assert vigilados(api, admin, srv["id"]) == []
    # Su alerta deja de tener sentido
    [alerta] = api.client.get("/api/alertas/", headers=api.auth(admin)).json()
    assert (alerta["estado"], alerta["resolucion"]) == ("resuelta", "sin_vigilancia")
    assert db_session.query(ServicioVigilado).count() == 0
    assert api.client.delete(f"/api/servidores/{srv['id']}/comprobaciones/{cid}", headers=api.auth(admin)).status_code == 404


@pytest.mark.parametrize("url", [
    "ftp://servidor/fichero", "localhost:8080", "http://", "http://usuario:clave@localhost/", "javascript:alert(1)",
])
def test_urls_no_validas(api, escenario, url):
    admin, srv = escenario
    assert crear_comprobacion(api, admin, srv["id"], url=url).status_code == 422


def test_nombres_repetidos_y_limite_por_servidor(api, escenario):
    admin, srv = escenario
    assert crear_comprobacion(api, admin, srv["id"], nombre="web").status_code == 201
    assert crear_comprobacion(api, admin, srv["id"], nombre="WEB").status_code == 409
    for i in range(19):
        assert crear_comprobacion(api, admin, srv["id"], nombre=f"c{i}").status_code == 201
    assert crear_comprobacion(api, admin, srv["id"], nombre="sobra").status_code == 400
    assert crear_comprobacion(api, admin, srv["id"], nombre="x", codigo_esperado=700).status_code == 422


def test_permisos_y_aislamiento_de_las_comprobaciones(api, escenario):
    admin, srv = escenario
    crear_comprobacion(api, admin, srv["id"])
    _, tecnico = api.crear_empleado(admin, "tecnico@origenes.com")
    otra = api.crear_empresa("Otra Empresa", "admin@otra-origenes.com")

    ruta = f"/api/servidores/{srv['id']}/comprobaciones"
    assert api.client.post(ruta, json={"nombre": "x", "url": "http://a.b"}, headers=api.auth(tecnico)).status_code == 403
    assert api.client.get(ruta, headers=api.auth(otra)).status_code == 404
    assert api.client.post(ruta, json={"nombre": "x", "url": "http://a.b"}, headers=api.auth(otra)).status_code == 404
    assert api.client.get(ruta, headers=api.auth(admin)).status_code == 200
