"""
Informes PDF: los datos que resume app/services/informe.py (métricas, disponibilidad, alertas,
servicios, discos y diagnóstico) y los documentos de app/services/pdf_generator.py, del servidor
y general, leyendo su texto con pypdf.
"""
import io
from datetime import datetime, timedelta, timezone

import pytest
from pypdf import PdfReader

from app.core.tiempo import a_utc_sin_zona
from app.models.models import Alerta, Empresa, MetricaHardware, ServicioVigilado, Servidor
from app.services import informe
from app.services.informe import (
    AlertaInforme, DiscoInforme, Disponibilidad, ResumenAlertas, ResumenMetrica, ServicioInforme,
    alertas_periodo, diagnosticar, discos, disponibilidad, resumir_general, resumir_metricas, resumir_servidor,
    servicios_periodo,
)
from app.services.pdf_generator import _techo, _texto_pdf, _tramos, crear_informe_general, crear_informe_servidor

FIN = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)
LECTURA = {"cpu_usage_pct": 10.0, "ram_usage_mb": 4000.0, "ram_total_mb": 8000.0, "disk_usage_pct": 20.0,
           "network_latency_ms": 15.0}


def texto(pdf: bytes) -> str:
    return "\n".join(pagina.extract_text() for pagina in PdfReader(io.BytesIO(pdf)).pages)


def paginas(pdf: bytes) -> int:
    return len(PdfReader(io.BytesIO(pdf)).pages)


@pytest.fixture
def empresa(db_session):
    empresa = Empresa(nombre="Logística Peñalara")
    db_session.add(empresa)
    db_session.commit()
    return empresa


@pytest.fixture
def servidor(db_session, empresa):
    srv = Servidor(nombre="srv-web · producción", ip_direccion="10.0.0.9", token_auth="hash", empresa_id=empresa.id)
    db_session.add(srv)
    db_session.commit()
    return srv


def lecturas(db, servidor, desde: datetime, minutos: int, cada: int = 60, **valores):
    """Una lectura cada `cada` segundos desde `desde` (incluido) durante `minutos`."""
    db.bulk_insert_mappings(MetricaHardware, [
        {**LECTURA, **valores, "servidor_id": servidor.id, "tiempo": a_utc_sin_zona(desde + timedelta(seconds=cada * i))}
        for i in range(minutos * 60 // cada)
    ])
    db.commit()


def alerta(db, servidor, inicio: datetime, dura: timedelta = None, gravedad="critico", tipo="umbral", clave="cpu",
           resolucion="automatica", mensaje="CPU alta"):
    nueva = Alerta(servidor_id=servidor.id, clave=clave, tipo=tipo, gravedad=gravedad, mensaje=mensaje,
                   estado="resuelta" if dura is not None else "activa", tiempo=inicio, ultima_vez=inicio,
                   resuelta_en=inicio + dura if dura is not None else None,
                   resolucion=resolucion if dura is not None else None)
    db.add(nueva)
    db.commit()
    return nueva


# -------------------------------------------------------------------
# Métricas
# -------------------------------------------------------------------
def test_resumen_de_metricas_con_media_maximo_p95_y_tiempo_sobre_los_limites(db_session, servidor):
    # Una hora: 50 minutos al 10 % de CPU y los 10 últimos al 97 % (crítico: 95 %)
    lecturas(db_session, servidor, FIN - timedelta(hours=1), 50)
    lecturas(db_session, servidor, FIN - timedelta(minutes=10), 10, cpu_usage_pct=97.0)

    r = resumir_metricas(db_session, servidor, FIN - timedelta(hours=24), FIN)
    cpu = r["cpu"]
    assert cpu.lecturas == 60
    assert cpu.media == pytest.approx((50 * 10 + 10 * 97) / 60)
    assert cpu.maximo == 97.0
    assert cpu.sobre_aviso == pytest.approx(10 / 60) and cpu.sobre_critico == pytest.approx(10 / 60)
    # p95 de las seis medias de 10 minutos (10, 10, 10, 10, 10 y 97)
    assert cpu.p95 == pytest.approx(75.25)
    assert cpu.estado == "critico"  # más del 5 % del tiempo por encima del crítico

    assert r["ram"].media == pytest.approx(50.0) and r["ram"].estado == "ok"
    assert r["red"].sobre_aviso == 0.0


def test_las_metricas_sin_lecturas_quedan_sin_datos(db_session, servidor):
    r = resumir_metricas(db_session, servidor, FIN - timedelta(hours=24), FIN)
    assert all(m.estado == "sin_datos" and m.lecturas == 0 and m.p95 is None for m in r.values())


@pytest.mark.parametrize("media, p95, sobre_critico, esperado", [
    (96.0, 97.0, 0.9, "critico"),   # la media supera el crítico
    (40.0, 70.0, 0.06, "critico"),  # más del 5 % del tiempo por encima del crítico
    (40.0, 85.0, 0.01, "aviso"),    # el p95 supera el aviso
    (40.0, 70.0, 0.01, "ok"),       # un pico suelto no cambia el estado
    (None, None, None, "sin_datos"),
])
def test_estado_de_una_metrica(media, p95, sobre_critico, esperado):
    r = ResumenMetrica("cpu", 100, media, 99.0, p95, 0.1, sobre_critico, aviso=80.0, critico=95.0)
    assert r.estado == esperado


# -------------------------------------------------------------------
# Disponibilidad
# -------------------------------------------------------------------
def test_disponibilidad_con_un_corte_de_tres_horas(db_session, servidor):
    # Lecturas cada minuto desde 12 h antes, salvo entre FIN-6 h y FIN-3 h
    lecturas(db_session, servidor, FIN - timedelta(hours=12), 6 * 60)
    lecturas(db_session, servidor, FIN - timedelta(hours=3), 3 * 60)

    d = disponibilidad(db_session, servidor, FIN - timedelta(hours=10), FIN)
    assert d.minutos_totales == 600
    assert d.minutos_con_datos == 4 * 60 + 3 * 60
    assert d.porcentaje == 70.0
    assert d.corte_mas_largo == timedelta(hours=3)


def test_la_disponibilidad_cuenta_desde_la_primera_lectura(db_session, servidor):
    """Un servidor dado de alta hace una hora no tiene un 4 % de disponibilidad en 24 h."""
    lecturas(db_session, servidor, FIN - timedelta(hours=1), 60)
    d = disponibilidad(db_session, servidor, FIN - timedelta(hours=24), FIN)
    assert d.porcentaje == 100.0 and d.corte_mas_largo < timedelta(minutes=2)


def test_disponibilidad_sin_lecturas(db_session, servidor):
    assert disponibilidad(db_session, servidor, FIN - timedelta(hours=24), FIN).porcentaje is None
    # Envió datos, pero ninguno en el periodo
    lecturas(db_session, servidor, FIN - timedelta(days=3), 30)
    d = disponibilidad(db_session, servidor, FIN - timedelta(hours=24), FIN)
    assert d.porcentaje == 0.0 and d.corte_mas_largo == timedelta(hours=24)


# -------------------------------------------------------------------
# Alertas del periodo
# -------------------------------------------------------------------
def test_alertas_que_coinciden_con_el_periodo(db_session, servidor):
    inicio = FIN - timedelta(hours=24)
    alerta(db_session, servidor, inicio - timedelta(hours=5), timedelta(hours=1), mensaje="antes")
    cruzada = alerta(db_session, servidor, inicio - timedelta(hours=1), timedelta(hours=2), mensaje="cruza el inicio")
    alerta(db_session, servidor, FIN - timedelta(hours=2), None, gravedad="aviso", mensaje="activa")
    alerta(db_session, servidor, FIN - timedelta(hours=5), timedelta(minutes=30), resolucion="manual", mensaje="a mano")
    alerta(db_session, servidor, FIN + timedelta(hours=1), timedelta(minutes=5), mensaje="después")
    alerta(db_session, servidor, FIN - timedelta(hours=8), timedelta(0), resolucion="migracion", mensaje="migración")
    alerta(db_session, servidor, FIN - timedelta(hours=9), timedelta(hours=1), gravedad="aviso",
           resolucion="sin_vigilancia", mensaje="dejó de vigilarse")

    r = alertas_periodo(db_session, [servidor], inicio, FIN)
    assert [a.alerta.mensaje for a in r.lista] == ["a mano", "cruza el inicio", "activa", "dejó de vigilarse"]
    assert (r.total, r.criticas, r.avisos) == (4, 2, 2)
    assert [a.alerta.mensaje for a in r.activas] == ["activa"]
    assert r.activas[0].duracion == timedelta(hours=2)

    de_la_cruzada = next(a for a in r.lista if a.alerta.id == cruzada.id)
    assert de_la_cruzada.duracion == timedelta(hours=2) and de_la_cruzada.en_periodo == timedelta(hours=1)
    # Media de las resueltas sola o a mano: (2 h + 30 min) / 2
    assert r.tiempo_medio_resolucion == timedelta(minutes=75)
    assert r.mas_larga.alerta.mensaje == "cruza el inicio"


# -------------------------------------------------------------------
# Servicios y discos
# -------------------------------------------------------------------
def test_servicios_con_su_estado_e_incidencias(db_session, servidor):
    db_session.add_all([
        ServicioVigilado(servidor_id=servidor.id, origen="sistema", nombre="nginx.service", estado="activo"),
        ServicioVigilado(servidor_id=servidor.id, origen="sistema", nombre="cron.service", estado="fallido"),
        ServicioVigilado(servidor_id=servidor.id, origen="docker", nombre="redis", estado="activo"),
    ])
    db_session.commit()
    for horas in (3, 6):
        alerta(db_session, servidor, FIN - timedelta(hours=horas), timedelta(minutes=10), tipo="servicio",
               clave="servicio:sistema:nginx.service", mensaje="nginx caído")
    alerta(db_session, servidor, FIN - timedelta(hours=4), timedelta(minutes=5), tipo="servicio",
           clave="servicio:docker:antiguo", mensaje="antiguo caído")

    alertas = alertas_periodo(db_session, [servidor], FIN - timedelta(hours=24), FIN)
    servicios = servicios_periodo(db_session, [servidor], alertas)
    assert [(s.nombre, s.incidencias) for s in servicios] == [
        ("cron.service", 0), ("nginx.service", 2), ("antiguo", 1), ("redis", 0)]
    assert servicios[0].con_problema_ahora
    assert servicios[1].con_problemas == timedelta(minutes=20)
    assert servicios[2].origen == "docker" and not servicios[2].vigilado


def test_discos_de_la_ultima_lectura(db_session, servidor):
    lecturas(db_session, servidor, FIN - timedelta(minutes=5), 5)
    lecturas(db_session, servidor, FIN, 1, discos_json=[
        {"device": "/", "usage_pct": 40.0, "free_gb": 120.0},
        {"device": "/var/lib/postgresql", "usage_pct": 96.5, "free_gb": 2.1},
        {"device": "/boot", "usage_pct": 86.0, "free_gb": 0.5},
    ])
    assert [(d.dispositivo, d.estado) for d in discos(db_session, servidor)] == [
        ("/var/lib/postgresql", "critico"), ("/boot", "aviso"), ("/", "ok")]


def test_sin_particiones_se_usa_el_disco_principal(db_session, servidor):
    lecturas(db_session, servidor, FIN, 1, disk_usage_pct=88.0, disk_free_gb=12.0)
    assert [(d.dispositivo, d.uso, d.estado) for d in discos(db_session, servidor)] == [("Disco principal", 88.0, "aviso")]


# -------------------------------------------------------------------
# Diagnóstico
# -------------------------------------------------------------------
def _metricas(**estados) -> dict[str, ResumenMetrica]:
    """Resúmenes con la media que da a cada métrica el estado pedido (ok si no se indica)."""
    media = {"ok": 20.0, "aviso": 70.0, "critico": 97.0}
    return {m: ResumenMetrica(m, 10, media[estados.get(m, "ok")], 99.0, media[estados.get(m, "ok")],
                              0.0, 0.0, aviso=60.0, critico=95.0) for m in ("cpu", "ram", "disco", "red")}


def test_diagnostico_estable():
    hallazgos = diagnosticar(_metricas(), Disponibilidad(100.0), ResumenAlertas(), [], [])
    assert [(h.gravedad, h.titulo) for h in hallazgos] == [("ok", "Funcionamiento estable")]


def test_diagnostico_sin_datos():
    sin_datos = {m: ResumenMetrica(m, 0, None, None, None, None, None, 80.0, 95.0) for m in ("cpu", "ram", "disco", "red")}
    hallazgos = diagnosticar(sin_datos, Disponibilidad(None), ResumenAlertas(), [], [])
    assert [(h.gravedad, h.titulo) for h in hallazgos] == [("info", "Sin datos en el periodo")]


def test_diagnostico_ordena_de_mas_a_menos_grave_y_usa_las_particiones():
    activa = Alerta(gravedad="critico", tipo="umbral", mensaje="RAM al 97 %")
    alertas = ResumenAlertas([AlertaInforme(activa, "srv", FIN - timedelta(hours=1), None, timedelta(hours=1),
                                            timedelta(hours=1))])
    servicios = [ServicioInforme("srv", "sistema", "cron.service", "fallido", True),
                 ServicioInforme("srv", "docker", "web", "activo", True, incidencias=2)]
    particiones = [DiscoInforme("/datos", 97.0, 1.0, "critico"), DiscoInforme("/", 30.0, 50.0, "ok")]

    hallazgos = diagnosticar(_metricas(cpu="aviso", ram="critico", disco="critico"), Disponibilidad(93.5),
                             alertas, servicios, particiones)
    titulos = [h.titulo for h in hallazgos]
    assert [h.gravedad for h in hallazgos] == sorted((h.gravedad for h in hallazgos),
                                                    key=informe.ORDEN_GRAVEDAD.get)
    assert {"Uso de RAM crítico", "Partición casi llena", "Disponibilidad baja", "1 alerta crítica sin resolver",
            "1 servicio caído ahora", "Uso de CPU elevado", "1 servicio con incidencias"} <= set(titulos)
    # Con particiones, el disco se diagnostica por partición y no por la media
    assert "Ocupación de disco crítica" not in titulos
    assert "/datos está al 97,0 % (1,0 GB libres)" in next(h.texto for h in hallazgos if h.titulo == "Partición casi llena")


# -------------------------------------------------------------------
# Documentos PDF
# -------------------------------------------------------------------
def _escenario_completo(db, servidor):
    lecturas(db, servidor, FIN - timedelta(days=2), 47 * 60, cada=120)
    lecturas(db, servidor, FIN - timedelta(minutes=30), 30, cpu_usage_pct=97.0,
             discos_json=[{"device": "/", "usage_pct": 91.0, "free_gb": 8.0}])
    alerta(db, servidor, FIN - timedelta(minutes=25), None, mensaje="CPU al 97 % durante 5 min (límite crítico: 95 %)")
    db.add(ServicioVigilado(servidor_id=servidor.id, origen="sistema", nombre="nginx.service", estado="activo"))
    db.commit()


@pytest.mark.parametrize("periodo", ["24h", "7d", "30d"])
def test_informe_de_servidor_en_cada_periodo(db_session, servidor, periodo):
    _escenario_completo(db_session, servidor)
    servidor.estado = "Online"
    resumen = resumir_servidor(db_session, servidor, informe.PERIODOS[periodo], FIN)
    pdf = crear_informe_servidor(resumen, "admin@example.com").getvalue()

    assert pdf.startswith(b"%PDF")
    contenido = texto(pdf)
    for seccion in ("Diagnóstico y recomendaciones", "Recursos", "Evolución en el periodo", "Discos",
                    "Alertas del periodo", "Servicios vigilados"):
        assert seccion in contenido
    assert "srv-web · producción" in contenido
    assert informe.PERIODOS[periodo].nombre in contenido
    assert "CPU al 97 % durante 5 min" in contenido
    assert "nginx.service" in contenido
    assert "Generado por admin@example.com" in contenido
    assert f"Página 1 de {paginas(pdf)}" in contenido


def test_informe_sin_datos(db_session, servidor):
    servidor.estado = "Offline"
    pdf = crear_informe_servidor(resumir_servidor(db_session, servidor, informe.PERIODOS["24h"], FIN), "a@b.com")
    contenido = texto(pdf.getvalue())
    assert "Sin datos en el periodo" in contenido
    assert "Sin lecturas en el periodo" in contenido  # en las gráficas
    assert "No hubo alertas en el periodo." in contenido


def test_muchas_alertas_ocupan_varias_paginas_y_se_resumen(db_session, servidor):
    lecturas(db_session, servidor, FIN - timedelta(hours=2), 120)
    for i in range(45):
        alerta(db_session, servidor, FIN - timedelta(minutes=20 * i + 30), timedelta(minutes=10), gravedad="aviso",
               mensaje=f"Alerta número {i}")
    servidor.estado = "Online"
    pdf = crear_informe_servidor(resumir_servidor(db_session, servidor, informe.PERIODOS["24h"], FIN), "a@b.com")
    contenido = texto(pdf.getvalue())
    assert paginas(pdf.getvalue()) >= 3
    assert "Y 5 alertas más" in contenido
    assert "Alerta número 0" in contenido and "Alerta número 44" not in contenido  # primero las recientes


def test_informe_general_ordena_de_peor_a_mejor(db_session, empresa, servidor):
    _escenario_completo(db_session, servidor)
    sano = Servidor(nombre="srv-sano", ip_direccion="10.0.0.10", token_auth="hash2", empresa_id=empresa.id)
    db_session.add(sano)
    db_session.commit()
    lecturas(db_session, sano, FIN - timedelta(hours=1), 60)
    servidor.estado, sano.estado = "Online", "Offline"

    resumen = resumir_general(db_session, [sano, servidor], empresa.nombre, informe.PERIODOS["7d"], FIN)
    assert [r.servidor.nombre for r in resumen.servidores] == ["srv-web · producción", "srv-sano"]
    assert resumen.online == 1 and resumen.alertas.total == 1

    contenido = texto(crear_informe_general(resumen, "admin@example.com").getvalue())
    for seccion in ("Logística Peñalara", "Necesitan atención", "Servidores", "Alertas del periodo",
                    "Servicios con incidencias", "srv-sano"):
        assert seccion in contenido


# -------------------------------------------------------------------
# Piezas del PDF
# -------------------------------------------------------------------
def test_texto_pdf_deja_solo_lo_que_tiene_la_fuente():
    assert _texto_pdf("Producción ñ · 90 %") == "Producción ñ · 90 %"
    assert _texto_pdf("Servidor 🚀 web") == "Servidor web"
    assert _texto_pdf("𝐒𝐌𝐈") == "SMI"  # letras matemáticas: se normalizan a las normales


@pytest.mark.parametrize("valor, tope", [(46, 60), (10, 10), (110, 120), (1150, 1200), (2.9, 3.2)])
def test_tope_del_eje_con_divisiones_redondas(valor, tope):
    assert _techo(valor) == pytest.approx(tope)


def test_la_serie_se_corta_donde_faltan_datos():
    t = [FIN + timedelta(minutes=10 * i) for i in (0, 1, 2, 6, 7)]
    tramos = _tramos([(x, 1.0) for x in t], 600)
    assert [len(tramo) for tramo in tramos] == [3, 2]


# -------------------------------------------------------------------
# API
# -------------------------------------------------------------------
@pytest.fixture
def equipo(api):
    admin = api.crear_empresa("Empresa Informes", "admin@informes.com")
    tecnico_id, tecnico = api.crear_empleado(admin, "tecnico@informes.com")
    srv_a = api.crear_servidor(admin, "SRV-ASIGNADO")
    srv_b = api.crear_servidor(admin, "SRV-OTRO")
    api.client.put(f"/api/servidores/{srv_a['id']}/asignar-usuarios", json={"usuario_ids": [tecnico_id]},
                   headers=api.auth(admin))
    for srv in (srv_a, srv_b):
        api.enviar_metrica(srv["token_auth"])
    return {"admin": admin, "tecnico": tecnico, "srv_a": srv_a, "srv_b": srv_b}


@pytest.mark.parametrize("periodo", ["24h", "7d", "30d"])
def test_descargar_el_informe_de_un_servidor(api, equipo, periodo):
    r = api.client.get(f"/api/servidores/{equipo['srv_a']['id']}/reporte-pdf", params={"periodo": periodo},
                       headers=api.auth(equipo["admin"]))
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert f'filename="Informe_SRV-ASIGNADO_{periodo}.pdf"' in r.headers["content-disposition"]
    assert "SRV-ASIGNADO" in texto(r.content)


def test_el_periodo_por_defecto_es_24_horas_y_se_valida(api, equipo):
    url = f"/api/servidores/{equipo['srv_a']['id']}/reporte-pdf"
    r = api.client.get(url, headers=api.auth(equipo["admin"]))
    assert r.status_code == 200 and "Últimas 24 horas" in texto(r.content)
    assert api.client.get(url, params={"periodo": "1y"}, headers=api.auth(equipo["admin"])).status_code == 422
    assert api.client.get("/api/servidores/reporte-pdf", params={"periodo": "x"},
                          headers=api.auth(equipo["admin"])).status_code == 422


def test_pdf_con_emojis_en_el_nombre_no_falla(api, equipo):
    """FPDF 1.x solo admitía Latin-1: un emoji en el nombre provocaba un error 500."""
    srv = api.crear_servidor(equipo["admin"], "Servidor 🚀 Producción")
    api.enviar_metrica(srv["token_auth"])

    r = api.client.get(f"/api/servidores/{srv['id']}/reporte-pdf", headers=api.auth(equipo["admin"]))
    assert r.status_code == 200
    assert r.content.startswith(b"%PDF")
    assert 'filename="Informe_Servidor_Produccion_24h.pdf"' in r.headers["content-disposition"]
    assert "Servidor Producción" in texto(r.content)


def test_informe_general_del_administrador_y_del_tecnico(api, equipo):
    r = api.client.get("/api/servidores/reporte-pdf", params={"periodo": "7d"}, headers=api.auth(equipo["admin"]))
    assert r.status_code == 200
    assert 'filename="Informe_general_Empresa_Informes_7d.pdf"' in r.headers["content-disposition"]
    contenido = texto(r.content)
    assert "SRV-ASIGNADO" in contenido and "SRV-OTRO" in contenido

    # El técnico solo ve el servidor que tiene asignado
    r = api.client.get("/api/servidores/reporte-pdf", headers=api.auth(equipo["tecnico"]))
    assert r.status_code == 200
    contenido = texto(r.content)
    assert "SRV-ASIGNADO" in contenido and "SRV-OTRO" not in contenido


def test_informe_general_sin_servidores(api):
    admin = api.crear_empresa("Empresa Vacía", "admin@vacia.com")
    assert api.client.get("/api/servidores/reporte-pdf", headers=api.auth(admin)).status_code == 404


def test_el_tecnico_no_descarga_el_informe_de_un_servidor_no_asignado(api, equipo):
    r = api.client.get(f"/api/servidores/{equipo['srv_b']['id']}/reporte-pdf", headers=api.auth(equipo["tecnico"]))
    assert r.status_code == 404
