"""
Registro de auditoría: qué acciones quedan registradas (con quién, sobre qué, el antes y el
después y la IP), que nunca se guardan secretos, quién puede consultarlo, los filtros, la
exportación a CSV y la purga por antigüedad.
"""
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.models.models import Alerta, RegistroAuditoria
from app.services.mantenimiento import purgar_datos_antiguos


def registros(api, token, **filtros) -> list[dict]:
    r = api.client.get("/api/auditoria/", params=filtros, headers=api.auth(token))
    assert r.status_code == 200, r.text
    return r.json()["registros"]


def ultimo(api, token, accion: str) -> dict:
    encontrados = [r for r in registros(api, token, limite=200) if r["accion"] == accion]
    assert encontrados, f"no hay ningún registro {accion}"
    return encontrados[0]


@pytest.fixture
def empresa(api):
    admin = api.crear_empresa("Empresa Auditada", "admin@auditada.com")
    tecnico_id, tecnico = api.crear_empleado(admin, "tecnico@auditada.com")
    srv = api.crear_servidor(admin, "SRV-AUDITADO")
    return {"admin": admin, "tecnico": tecnico, "tecnico_id": tecnico_id, "srv": srv}


# -------------------------------------------------------------------
# Qué se registra
# -------------------------------------------------------------------
def test_alta_de_empresa_usuarios_y_servidor(api, empresa):
    lista = registros(api, empresa["admin"])
    acciones = [r["accion"] for r in reversed(lista)]
    # Del más antiguo al más reciente: alta de la empresa, inicios de sesión, alta del técnico y del servidor
    assert acciones[0] == "empresa.crear"
    assert {"sesion.inicio", "usuario.crear", "servidor.crear"} <= set(acciones)

    alta = ultimo(api, empresa["admin"], "servidor.crear")
    assert alta["usuario_email"] == "admin@auditada.com"
    assert alta["categoria"] == "configuracion" and alta["accion_texto"] == "Alta de servidor"
    assert alta["objetivo_tipo"] == "servidor" and alta["objetivo_id"] == empresa["srv"]["id"]
    assert alta["objetivo_nombre"] == "SRV-AUDITADO"
    assert alta["ip"] == "testclient"  # la IP del cliente de pruebas de FastAPI

    usuario = ultimo(api, empresa["admin"], "usuario.crear")
    assert usuario["detalle"] == "Alta de tecnico@auditada.com como técnico"


def test_reglas_de_alerta_con_el_antes_y_el_despues(api, empresa):
    url = f"/api/servidores/{empresa['srv']['id']}/reglas-alerta"
    reglas = {"aviso_cpu": 70, "umbral_cpu": 90, "aviso_ram": 85, "umbral_ram": 95, "aviso_disco": 85,
              "umbral_disco": 95, "aviso_red": 300, "umbral_red": 1000, "alerta_duracion_min": 5,
              "alerta_desconexion": True, "sensibilidad": "alta"}
    r = api.client.put(url, json=reglas, headers=api.auth(empresa["admin"]))
    assert r.status_code == 200, r.text

    registro = ultimo(api, empresa["admin"], "servidor.reglas")
    assert registro["detalle"] == "Cambió 3 reglas de alerta"
    assert {(c["campo"], c["antes"], c["despues"]) for c in registro["cambios"]} == {
        ("CPU · aviso (%)", 80.0, 70), ("CPU · crítico (%)", 95.0, 90), ("Sensibilidad", "media", "alta")}

    # Guardar sin cambiar nada no deja registro
    assert api.client.put(url, json=reglas, headers=api.auth(empresa["admin"])).status_code == 200
    assert len([r for r in registros(api, empresa["admin"]) if r["accion"] == "servidor.reglas"]) == 1


def test_el_borrado_de_un_servidor_se_conserva(api, empresa):
    srv = empresa["srv"]
    auth = api.auth(empresa["admin"])
    api.client.put(f"/api/servidores/{srv['id']}", json={"nombre": "SRV-NUEVO"}, headers=auth)
    assert api.client.delete(f"/api/servidores/{srv['id']}", headers=auth).status_code == 200

    borrado = ultimo(api, empresa["admin"], "servidor.eliminar")
    assert borrado["objetivo_nombre"] == "SRV-NUEVO" and "con todo su histórico" in borrado["detalle"]
    renombrado = ultimo(api, empresa["admin"], "servidor.renombrar")
    assert renombrado["cambios"] == [{"campo": "Nombre", "antes": "SRV-AUDITADO", "despues": "SRV-NUEVO"}]
    # Y se sigue pudiendo filtrar por el servidor borrado
    assert {r["accion"] for r in registros(api, empresa["admin"], servidor_id=srv["id"])} >= {
        "servidor.crear", "servidor.renombrar", "servidor.eliminar"}


def test_silencio_tecnicos_y_servicios_vigilados(api, empresa):
    srv, auth = empresa["srv"], api.auth(empresa["admin"])
    api.client.post(f"/api/servidores/{srv['id']}/silenciar", json={"minutos": 60}, headers=auth)
    api.client.put(f"/api/servidores/{srv['id']}/asignar-usuarios", json={"usuario_ids": [empresa["tecnico_id"]]},
                   headers=auth)
    api.client.put(f"/api/servidores/{srv['id']}/servicios-vigilados",
                   json={"servicios": [{"origen": "sistema", "nombre": "nginx.service"},
                                       {"origen": "docker", "nombre": "web"}]}, headers=auth)

    assert ultimo(api, empresa["admin"], "servidor.silencio")["detalle"] == "Notificaciones silenciadas durante 1 h"
    tecnicos = ultimo(api, empresa["admin"], "servidor.tecnicos")
    # Quien crea el servidor queda asignado a él
    assert tecnicos["cambios"] == [{"campo": "Con acceso", "antes": "admin@auditada.com", "despues": "tecnico@auditada.com"}]
    vigilados = ultimo(api, empresa["admin"], "servicios.vigilados")
    assert vigilados["detalle"] == "Empezó a vigilar 2 servicios"
    assert {c["campo"] for c in vigilados["cambios"]} == {"nginx.service", "[docker] web"}


def test_comprobaciones_http(api, empresa):
    url = f"/api/servidores/{empresa['srv']['id']}/comprobaciones"
    auth = api.auth(empresa["admin"])
    creada = api.client.post(url, json={"nombre": "Web", "url": "https://ejemplo.com"}, headers=auth).json()
    api.client.put(f"{url}/{creada['id']}", json={"nombre": "Web", "url": "https://ejemplo.com/salud",
                                                  "latencia_max_ms": 800}, headers=auth)
    api.client.delete(f"{url}/{creada['id']}", headers=auth)

    editada = ultimo(api, empresa["admin"], "comprobacion.editar")
    assert {(c["campo"], c["antes"], c["despues"]) for c in editada["cambios"]} == {
        ("URL", "https://ejemplo.com", "https://ejemplo.com/salud"), ("Latencia máxima (ms)", None, 800)}
    assert "https://ejemplo.com/salud" in ultimo(api, empresa["admin"], "comprobacion.borrar")["detalle"]


def test_reconocer_y_resolver_una_alerta(api, empresa, db_session):
    alerta = Alerta(servidor_id=uuid.UUID(empresa["srv"]["id"]), clave="cpu", tipo="umbral", gravedad="critico",
                    estado="activa", mensaje="CPU al 99 %", tiempo=datetime.now(timezone.utc))
    db_session.add(alerta)
    db_session.commit()
    auth = api.auth(empresa["admin"])
    api.client.patch(f"/api/alertas/{alerta.id}/reconocer", headers=auth)
    api.client.patch(f"/api/alertas/{alerta.id}/reconocer", headers=auth)  # la segunda vez no cuenta
    api.client.patch(f"/api/alertas/{alerta.id}/resolver", headers=auth)

    de_alertas = registros(api, empresa["admin"], categoria="alertas")
    assert [r["accion"] for r in de_alertas] == ["alerta.resolver", "alerta.reconocer"]
    assert de_alertas[0]["detalle"] == f"«CPU al 99 %» (alerta n.º {alerta.id})"
    assert de_alertas[0]["objetivo_nombre"] == "SRV-AUDITADO"


def test_descarga_de_informes(api, empresa):
    api.enviar_metrica(empresa["srv"]["token_auth"])
    api.client.get(f"/api/servidores/{empresa['srv']['id']}/reporte-pdf", params={"periodo": "7d"},
                   headers=api.auth(empresa["admin"]))
    api.client.get("/api/servidores/reporte-pdf", headers=api.auth(empresa["admin"]))

    informes = registros(api, empresa["admin"], categoria="informes")
    assert [(r["accion"], r["detalle"]) for r in informes] == [
        ("informe.general", "Informe general (últimas 24 horas, 1 servidor)"),
        ("informe.servidor", "Informe del servidor (últimos 7 días)"),
    ]


# -------------------------------------------------------------------
# Accesos y secretos
# -------------------------------------------------------------------
def test_inicios_de_sesion_correctos_y_fallidos(api, empresa):
    api.client.post("/api/usuarios/login", data={"username": "tecnico@auditada.com", "password": "mala"})
    api.client.post("/api/usuarios/login", data={"username": "nadie@auditada.com", "password": "mala"})

    fallidos = [r for r in registros(api, empresa["admin"], categoria="accesos") if r["accion"] == "sesion.fallido"]
    # El de una cuenta que no existe no se puede atribuir a ninguna empresa: no consta
    assert [(r["usuario_email"], r["detalle"]) for r in fallidos] == [("tecnico@auditada.com", "Contraseña incorrecta")]
    assert ultimo(api, empresa["admin"], "sesion.inicio")["ip"] == "testclient"


def test_los_intentos_bloqueados_no_llenan_el_registro(api, empresa, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "LOGIN_MAX_INTENTOS", 2)
    for _ in range(6):
        api.client.post("/api/usuarios/login", data={"username": "tecnico@auditada.com", "password": "mala"})
    fallidos = [r for r in registros(api, empresa["admin"], limite=200) if r["accion"] == "sesion.fallido"]
    assert len(fallidos) == 2  # después responde 429 sin comprobar la contraseña


def test_nunca_se_guardan_secretos(api, empresa, db_session):
    auth = api.auth(empresa["admin"])
    webhook = "https://discord.com/api/webhooks/123/secreto-del-webhook"
    api.client.put("/api/usuarios/ajustes", json={"discord_webhook": webhook, "slack_webhook": None,
                                                  "recibir_alertas_email": False}, headers=auth)
    api.client.put("/api/usuarios/empresa/smtp", json={"smtp_host": "smtp.ejemplo.com", "smtp_port": 587,
                                                       "smtp_user": "avisos", "smtp_password": "clave-smtp-secreta",
                                                       "smtp_from": "avisos@ejemplo.com"}, headers=auth)
    token = api.client.post(f"/api/servidores/{empresa['srv']['id']}/regenerar-token", headers=auth).json()["token_auth"]
    # Tras cambiar la contraseña, el token anterior deja de valer: se sigue con el nuevo
    sesion = api.client.put("/api/usuarios/me/password", json={"password_actual": "Password123!",
                                                               "password_nueva": "OtraClave456!"},
                            headers=auth).json()["access_token"]

    avisos = ultimo(api, sesion, "cuenta.avisos")
    assert {"campo": "Webhook de Discord", "antes": None, "despues": "(oculto)"} in avisos["cambios"]
    assert {"campo": "Recibir alertas por correo", "antes": True, "despues": False} in avisos["cambios"]
    smtp = ultimo(api, sesion, "empresa.smtp")
    assert {"campo": "Contraseña SMTP", "antes": None, "despues": "(oculto)"} in smtp["cambios"]
    assert ultimo(api, sesion, "servidor.token")["detalle"].startswith("Generó un token nuevo")
    assert ultimo(api, sesion, "cuenta.password")["categoria"] == "accesos"

    # Nada de lo guardado contiene los secretos ni el hash de una contraseña
    volcado = " ".join(str(vars(r)) for r in db_session.query(RegistroAuditoria))
    for secreto in (webhook, "secreto-del-webhook", "clave-smtp-secreta", token, "OtraClave456!", "$2b$"):
        assert secreto not in volcado


def test_contrasenas_asignadas_y_recuperadas(api, empresa, monkeypatch):
    import re
    from app.api import usuarios as api_usuarios
    correos = []
    monkeypatch.setattr(api_usuarios, "enviar_email", lambda empresa, para, asunto, cuerpo: correos.append(cuerpo) or True)

    api.client.put(f"/api/usuarios/empleados/{empresa['tecnico_id']}/password", json={"password_nueva": "Temporal123!"},
                   headers=api.auth(empresa["admin"]))
    api.client.post("/api/usuarios/recuperar-password", json={"email": "tecnico@auditada.com"})
    api.client.post("/api/usuarios/recuperar-password", json={"email": "nadie@auditada.com"})
    token = re.search(r"/restablecer\?token=(\S+)", correos[0]).group(1)
    api.client.post("/api/usuarios/restablecer-password", json={"token": token, "password_nueva": "Recuperada1!"})

    accesos = registros(api, empresa["admin"], categoria="accesos")
    assert [(r["accion"], r["usuario_email"]) for r in accesos[:3]] == [
        ("cuenta.restablecer", "tecnico@auditada.com"),
        ("cuenta.recuperar", "tecnico@auditada.com"),
        ("usuario.password", "admin@auditada.com"),
    ]
    assert accesos[2]["objetivo_nombre"] == "tecnico@auditada.com"
    assert token not in str(accesos)


# -------------------------------------------------------------------
# Quién lo ve
# -------------------------------------------------------------------
def test_solo_los_administradores_de_la_empresa(api, empresa):
    assert api.client.get("/api/auditoria/", headers=api.auth(empresa["tecnico"])).status_code == 403
    assert api.client.get("/api/auditoria/exportar", headers=api.auth(empresa["tecnico"])).status_code == 403
    assert api.client.get("/api/auditoria/").status_code == 401

    otra = api.crear_empresa("Otra Empresa", "admin@otra.com")
    de_otra = registros(api, otra, limite=200)
    assert de_otra and all("auditada" not in (r["usuario_email"] or "") for r in de_otra)
    assert not registros(api, otra, servidor_id=empresa["srv"]["id"])


def test_no_se_puede_modificar_ni_borrar(api, empresa):
    auth = api.auth(empresa["admin"])
    registro_id = registros(api, empresa["admin"])[0]["id"]
    for metodo in ("put", "patch", "delete"):
        r = getattr(api.client, metodo)(f"/api/auditoria/{registro_id}", headers=auth)
        assert r.status_code in (404, 405)
    assert api.client.delete("/api/auditoria/", headers=auth).status_code == 405


# -------------------------------------------------------------------
# Filtros, páginas y exportación
# -------------------------------------------------------------------
def test_filtros_y_paginas(api, empresa):
    auth = api.auth(empresa["admin"])
    for nombre in ("SRV-A", "SRV-B", "SRV-C"):
        api.crear_servidor(empresa["admin"], nombre)

    r = api.client.get("/api/auditoria/", params={"limite": 2, "categoria": "configuracion"}, headers=auth).json()
    assert r["total"] >= 5 and len(r["registros"]) == 2
    siguiente = api.client.get("/api/auditoria/", params={"limite": 2, "desplazamiento": 2, "categoria": "configuracion"},
                               headers=auth).json()
    assert {x["id"] for x in r["registros"]}.isdisjoint(x["id"] for x in siguiente["registros"])

    assert [x["objetivo_nombre"] for x in registros(api, empresa["admin"], q="srv-b")] == ["SRV-B"]
    # El técnico inició sesión al crearlo (filtro por correo, sin distinguir mayúsculas)
    assert {x["usuario_email"] for x in registros(api, empresa["admin"], usuario="TECNICO@auditada.com")} == {
        "tecnico@auditada.com"}
    futuro = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    pasado = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    assert registros(api, empresa["admin"], desde=futuro) == []
    assert registros(api, empresa["admin"], hasta=pasado) == []
    assert len(registros(api, empresa["admin"], desde=pasado, hasta=futuro, limite=200)) == len(
        registros(api, empresa["admin"], limite=200))
    assert api.client.get("/api/auditoria/", params={"categoria": "otra"}, headers=auth).status_code == 422


def test_exportar_a_csv(api, empresa):
    api.crear_servidor(empresa["admin"], "=HIPERVINCULO(\"http://malo\")")
    r = api.client.get("/api/auditoria/exportar", params={"categoria": "configuracion"},
                       headers=api.auth(empresa["admin"]))
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert 'filename="Auditoria_Empresa_Auditada_' in r.headers["content-disposition"]

    texto = r.content.decode("utf-8-sig")
    lineas = texto.strip().splitlines()
    assert lineas[0] == "Fecha (hora peninsular);Usuario;Categoría;Acción;Objetivo;Detalle;Cambios;IP"
    assert any("Alta de servidor" in linea and "SRV-AUDITADO" in linea for linea in lineas[1:])
    # Un nombre que empieza por = no se exporta como fórmula
    assert "'=HIPERVINCULO" in texto
    # La propia exportación queda registrada
    assert ultimo(api, empresa["admin"], "auditoria.exportar")["detalle"].startswith("Exportó ")


# -------------------------------------------------------------------
# Retención
# -------------------------------------------------------------------
def test_la_purga_borra_los_registros_antiguos(api, empresa, db_session, monkeypatch):
    from app.core.config import settings

    viejo = db_session.query(RegistroAuditoria).first()
    viejo.momento = datetime.now(timezone.utc) - timedelta(days=400)
    db_session.commit()
    total = db_session.query(RegistroAuditoria).count()

    assert purgar_datos_antiguos(db_session)["auditoria"] == 1
    assert db_session.query(RegistroAuditoria).count() == total - 1

    monkeypatch.setattr(settings, "RETENCION_AUDITORIA_DIAS", 0)
    for registro in db_session.query(RegistroAuditoria):
        registro.momento = datetime.now(timezone.utc) - timedelta(days=4000)
    db_session.commit()
    assert purgar_datos_antiguos(db_session)["auditoria"] == 0


def test_borrar_un_usuario_conserva_su_correo_en_el_registro(api, empresa, db_session):
    api.client.post("/api/usuarios/login", data={"username": "tecnico@auditada.com", "password": "Password123!"})
    r = api.client.delete(f"/api/usuarios/empleados/{empresa['tecnico_id']}", headers=api.auth(empresa["admin"]))
    assert r.status_code == 200

    db_session.expire_all()
    del_tecnico = [x for x in db_session.query(RegistroAuditoria) if x.usuario_email == "tecnico@auditada.com"]
    assert del_tecnico and all(x.usuario_id is None for x in del_tecnico)
    assert ultimo(api, empresa["admin"], "usuario.eliminar")["detalle"] == "Borró la cuenta de tecnico@auditada.com (técnico)"
