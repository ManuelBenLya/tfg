"""Comprobaciones HTTP contra un servidor web local de prueba."""
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from smi_agente import comprobaciones


class Manejador(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/lento":
            time.sleep(0.3)
        codigo = {"/error": 500, "/redirige": 301}.get(self.path, 200)
        self.send_response(codigo)
        if codigo == 301:
            self.send_header("Location", "/destino")
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *_):
        pass


@pytest.fixture(scope="module")
def web():
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
    hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()
    yield f"http://127.0.0.1:{servidor.server_address[1]}"
    servidor.shutdown()


def puerto_libre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def una(nombre="web", url="", **extra):
    return {"nombre": nombre, "url": url, "codigo_esperado": None, "latencia_max_ms": None, **extra}


def test_resultados_de_las_comprobaciones(web):
    resultados = {r["nombre"]: r for r in comprobaciones.ejecutar_todas([
        una("ok", f"{web}/salud"),
        una("lenta", f"{web}/lento", latencia_max_ms=100),
        una("error", f"{web}/error"),
        una("redirige", f"{web}/redirige"),
        una("espera-200", f"{web}/redirige", codigo_esperado=200),
        una("caida", f"http://127.0.0.1:{puerto_libre()}/"),
    ])}
    assert resultados["ok"]["estado"] == "activo"
    assert resultados["ok"]["origen"] == "http"
    assert resultados["ok"]["descripcion"] == f"{web}/salud"
    assert resultados["ok"]["detalle"]["codigo"] == 200
    assert resultados["lenta"]["estado"] == "degradado"
    assert resultados["lenta"]["detalle"]["latencia_ms"] >= 300
    assert resultados["error"]["estado"] == "fallido"
    assert resultados["error"]["detalle"] == {"codigo": 500, "latencia_ms": resultados["error"]["detalle"]["latencia_ms"],
                                              "esperado": "2xx o 3xx"}
    assert resultados["redirige"]["estado"] == "activo"  # una redirección es una respuesta válida
    assert resultados["espera-200"]["estado"] == "fallido"  # ...salvo que se espere otro código
    assert resultados["caida"]["estado"] == "fallido"
    assert "no se pudo conectar" in resultados["caida"]["detalle"]["error"]


def test_solo_se_aceptan_comprobaciones_bien_formadas():
    recibidas = [
        una("web", "http://localhost/salud", codigo_esperado=200),
        una("ftp", "ftp://servidor/"),
        {"nombre": "", "url": "http://a"},
        "no es un objeto",
        una("raro", "https://x.example", codigo_esperado=True, latencia_max_ms=-5),
    ] + [una(f"c{i}", "http://localhost/") for i in range(30)]
    validas = comprobaciones.validar(recibidas)
    assert validas[0] == una("web", "http://localhost/salud", codigo_esperado=200)
    assert [v["nombre"] for v in validas[:2]] == ["web", "raro"]
    assert validas[1]["codigo_esperado"] is None and validas[1]["latencia_max_ms"] is None
    assert len(validas) <= comprobaciones.MAX_COMPROBACIONES
    assert comprobaciones.validar(None) == [] and comprobaciones.validar({"a": 1}) == []
