"""
Comprobaciones HTTP: el panel define las URLs y el agente las pide desde el propio servidor
(así sirven direcciones internas como http://localhost:8080/health). Solo se mira el código de
respuesta y el tiempo hasta recibirla; el contenido no se lee ni se envía a ninguna parte.
"""
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

import requests

MAX_COMPROBACIONES = 20
TIMEOUT = (4, 8)  # Conexión, respuesta (segundos)


def validar(lista) -> list[dict]:
    """Se queda con las comprobaciones bien formadas que ha enviado el backend."""
    if not isinstance(lista, list):
        return []
    validas = []
    for item in lista[:MAX_COMPROBACIONES]:
        if not isinstance(item, dict):
            continue
        nombre, url = item.get("nombre"), item.get("url")
        if not (isinstance(nombre, str) and nombre and isinstance(url, str)):
            continue
        partes = urlsplit(url)
        if partes.scheme not in ("http", "https") or not partes.hostname:
            continue
        codigo, latencia = item.get("codigo_esperado"), item.get("latencia_max_ms")
        validas.append({
            "nombre": nombre[:100],
            "url": url[:500],
            "codigo_esperado": codigo if isinstance(codigo, int) and not isinstance(codigo, bool) else None,
            "latencia_max_ms": latencia if isinstance(latencia, int) and not isinstance(latencia, bool) and latencia > 0 else None,
        })
    return validas


def _motivo(error: requests.RequestException) -> str:
    if isinstance(error, requests.exceptions.SSLError):
        return "certificado TLS no válido"
    if isinstance(error, requests.exceptions.ConnectTimeout):
        return f"sin conexión en {TIMEOUT[0]} s"
    if isinstance(error, requests.exceptions.Timeout):
        return f"sin respuesta en {TIMEOUT[1]} s"
    if isinstance(error, requests.exceptions.ConnectionError):
        return "no se pudo conectar (¿la aplicación está parada?)"
    return f"error en la petición ({type(error).__name__})"


def comprobar(comprobacion: dict, sesion: requests.Session) -> dict:
    """Ejecuta una comprobación y la devuelve como servicio de origen "http"."""
    resultado = {"origen": "http", "nombre": comprobacion["nombre"], "descripcion": comprobacion["url"], "arranque": None}
    inicio = time.perf_counter()
    try:
        # Sin seguir redirecciones: una 301 cuenta como respuesta (salvo que se espere otro código)
        respuesta = sesion.get(comprobacion["url"], timeout=TIMEOUT, allow_redirects=False, stream=True)
        latencia = round((time.perf_counter() - inicio) * 1000)
        codigo = respuesta.status_code
        respuesta.close()
    except requests.RequestException as error:
        return {**resultado, "estado": "fallido", "detalle": {"error": _motivo(error)}}

    detalle = {"codigo": codigo, "latencia_ms": latencia}
    esperado = comprobacion.get("codigo_esperado")
    correcto = codigo == esperado if esperado else 200 <= codigo < 400
    if not correcto:
        detalle["esperado"] = esperado or "2xx o 3xx"
        return {**resultado, "estado": "fallido", "detalle": detalle}
    limite = comprobacion.get("latencia_max_ms")
    if limite and latencia > limite:
        detalle["latencia_max_ms"] = limite
        return {**resultado, "estado": "degradado", "detalle": detalle}
    return {**resultado, "estado": "activo", "detalle": detalle}


def ejecutar_todas(comprobaciones: list[dict]) -> list[dict]:
    """Todas a la vez, para que una URL que no responde no retrase las demás."""
    if not comprobaciones:
        return []
    # Sesión propia, sin las cabeceras ni el token que se usan con el backend
    with requests.Session() as sesion, ThreadPoolExecutor(max_workers=min(len(comprobaciones), 10)) as hilos:
        sesion.headers["User-Agent"] = "smi-agente/comprobacion"
        return list(hilos.map(lambda c: comprobar(c, sesion), comprobaciones))
