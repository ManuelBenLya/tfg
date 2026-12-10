"""
Agente de monitorización de SMI.

Recoge métricas de hardware (CPU, RAM, discos y latencia de red) cada pocos segundos y las
envía al backend. Tiene dos modos:

  * Con interfaz (por defecto): icono en la bandeja del sistema con PyQt6.
        python agente.py
  * Sin interfaz, para servidores sin escritorio o como servicio de systemd:
        python agente.py --sin-interfaz --url https://backend/api/metricas/ --token TOKEN
    (también admite las variables de entorno SMI_API_URL y SMI_TOKEN).

PyQt6 solo se importa en el modo con interfaz, así que en un servidor basta con instalar
psutil y requests.
"""
import argparse
import os
import platform
import queue
import re
import signal
import stat
import subprocess
import sys
import threading
import time
from collections import deque
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit

import psutil
import requests

from smi_agente import acciones, cluster, comprobaciones, contenedores, sistema
from smi_agente.comun import FuenteParada, NoInstalado, ServiciosNoDisponibles

NOMBRE = "SMI Agente"
ES_WINDOWS = platform.system().lower() == "windows"

INTERVALO_SEGUNDOS = 5
HOST_PING = os.environ.get("SMI_PING_HOST", "8.8.8.8")
# (conexión, lectura): sin timeout, un backend colgado bloqueaba el agente para siempre
TIMEOUT_PETICION = (5, 15)
# Lecturas guardadas mientras el backend no responde: 720 x 5 s = 1 hora
MAX_PENDIENTES = 720
# Lecturas pendientes que se reenvían en cada ciclo, para no retrasar las nuevas
REENVIOS_POR_CICLO = 30
INTERVALO_CARPETAS_SEGUNDOS = 300
# La lista de servicios (sistema, Docker, comprobaciones HTTP) se envía una vez por minuto
INTERVALO_SERVICIOS_SEGUNDOS = 60
# Si una fuente no existe en el equipo (sin systemd, sin Docker) o el backend no admite
# servicios, se reintenta cada hora
PAUSA_SERVICIOS_NO_DISPONIBLES = 3600

# Se conserva el nombre original de QSettings para no perder la configuración ya guardada
ORGANIZACION_QSETTINGS = "MiTFG"
APLICACION_QSETTINGS = "AgenteMonitorizacion"


# --------------------------------------------------------------------------------------
# Utilidades
# --------------------------------------------------------------------------------------

def normalizar_url(url: str) -> str:
    """
    Completa la URL de la API: admite "backend.com", "https://backend.com",
    ".../api" o ".../api/metricas" y devuelve siempre ".../api/metricas/".
    """
    url = (url or "").strip()
    if not url:
        return ""
    if "://" not in url:
        local = url.startswith(("localhost", "127.", "192.168.", "10."))
        url = ("http://" if local else "https://") + url

    partes = urlsplit(url)
    ruta = partes.path.rstrip("/")
    if ruta.endswith("/api/metricas"):
        ruta += "/"
    elif ruta.endswith("/api"):
        ruta += "/metricas/"
    elif ruta == "":
        ruta = "/api/metricas/"
    else:
        ruta = partes.path  # Ruta personalizada: se respeta tal cual
    return urlunsplit((partes.scheme, partes.netloc, ruta, partes.query, ""))


def medir_latencia(host: str) -> float | None:
    """Latencia ICMP con el comando ping del sistema. None si no se pudo medir."""
    comando = ["ping", "-n", "1", "-w", "2000", host] if ES_WINDOWS else ["ping", "-c", "1", "-W", "2", host]
    opciones = {}
    if ES_WINDOWS:
        # Evita que se abra una ventana de consola en cada ping con el ejecutable sin consola
        opciones["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        resultado = subprocess.run(comando, capture_output=True, text=True, timeout=4, **opciones)
        if resultado.returncode == 0:
            # Compatible con Windows ("tiempo=Xms", "tiempo<1ms") y Linux/macOS ("time=X ms")
            coincidencia = re.search(r"(?:time|tiempo)\s*[=<]\s*([\d.,]+)\s*ms", resultado.stdout, re.IGNORECASE)
            if coincidencia:
                return round(float(coincidencia.group(1).replace(",", ".")), 2)
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    # Antes se devolvía 0.0, que en las gráficas parecía una red perfecta
    return None


def tamano_carpeta_gb(ruta: str) -> float:
    """Tamaño de una carpeta en GB. Los ficheros sin permiso de lectura se ignoran."""
    total = 0
    for directorio, _, ficheros in os.walk(ruta):
        for nombre in ficheros:
            try:
                ruta_fichero = os.path.join(directorio, nombre)
                if not os.path.islink(ruta_fichero):
                    total += os.path.getsize(ruta_fichero)
            except OSError:
                continue
    return round(total / 1024**3, 2)


class CacheCarpetas:
    """
    Calcula en un hilo aparte el tamaño de las carpetas del sistema, logs y base de datos.
    Recorrer C:\\Windows puede tardar minutos: hacerlo en el bucle principal dejaba de
    enviar métricas y el servidor aparecía Offline cada 5 minutos.
    """

    def __init__(self):
        self.valores = {"os_gb": 0.0, "logs_gb": 0.0, "db_gb": 0.0}
        self._parar = threading.Event()
        self._hilo = threading.Thread(target=self._bucle, name="tamano-carpetas", daemon=True)

    def iniciar(self):
        if not self._hilo.is_alive():
            self._hilo.start()

    def detener(self):
        self._parar.set()

    def _bucle(self):
        if ES_WINDOWS:
            rutas = {"os_gb": "C:\\Windows", "logs_gb": "C:\\Windows\\System32\\winevt\\Logs", "db_gb": None}
        else:
            rutas = {"os_gb": "/usr", "logs_gb": "/var/log", "db_gb": "/var/lib/postgresql"}
        while not self._parar.is_set():
            self.valores = {
                clave: tamano_carpeta_gb(ruta) if ruta and os.path.isdir(ruta) else 0.0
                for clave, ruta in rutas.items()
            }
            self._parar.wait(INTERVALO_CARPETAS_SEGUNDOS)


def recolectar_metricas(carpetas: CacheCarpetas) -> dict:
    """Toma una lectura del equipo con el formato que espera POST /api/metricas/."""
    tiempo = datetime.now(timezone.utc)
    cpu = psutil.cpu_percent(interval=1)
    memoria = psutil.virtual_memory()
    # Memoria realmente ocupada (sin contar la caché de disco, que el sistema libera si hace falta)
    ram_usada_mb = (memoria.total - memoria.available) / 1024**2

    discos = []
    for particion in psutil.disk_partitions(all=False):
        if "cdrom" in particion.opts or particion.fstype == "":
            continue
        # Disqueteras antiguas (A:/B:) que aún aparecen en algunos equipos Windows
        if ES_WINDOWS and particion.device.startswith(("A:", "B:")):
            continue
        try:
            uso = psutil.disk_usage(particion.mountpoint)
        except OSError:
            continue
        principal = particion.mountpoint.upper().startswith("C:") if ES_WINDOWS else particion.mountpoint == "/"
        desglose = carpetas.valores if principal else {"os_gb": 0.0, "logs_gb": 0.0, "db_gb": 0.0}
        discos.append({
            "device": particion.mountpoint,
            "usage_pct": round(uso.percent, 2),
            "free_gb": round(uso.free / 1024**3, 2),
            **desglose,
        })

    raiz = "C:\\" if ES_WINDOWS else "/"
    principal = next((d for d in discos if d["device"] == raiz), discos[0] if discos else None)

    return {
        "cpu_usage_pct": round(cpu, 2),
        "ram_usage_mb": round(ram_usada_mb, 2),
        # Con el total el backend calcula el % de RAM, que es lo que se compara con el umbral
        "ram_total_mb": round(memoria.total / 1024**2, 2),
        "disk_usage_pct": principal["usage_pct"] if principal else 0.0,
        "disk_os_gb": principal["os_gb"] if principal else 0.0,
        "disk_db_gb": principal["db_gb"] if principal else 0.0,
        "disk_logs_gb": principal["logs_gb"] if principal else 0.0,
        "disk_free_gb": principal["free_gb"] if principal else 0.0,
        "network_latency_ms": medir_latencia(HOST_PING),
        "discos_json": discos,
        "tiempo": tiempo.isoformat(),
    }


def url_servicios(url_metricas: str) -> str | None:
    """.../api/metricas/ -> .../api/servicios/. Con una ruta personalizada no se envían."""
    partes = urlsplit(url_metricas)
    if not partes.path.endswith("/metricas/"):
        return None
    ruta = partes.path[: -len("metricas/")] + "servicios/"
    return urlunsplit((partes.scheme, partes.netloc, ruta, partes.query, ""))


def url_resultado_accion(url_metricas: str, accion_id: int) -> str | None:
    base = url_servicios(url_metricas)
    return f"{base}acciones/{accion_id}/resultado" if base else None


def mensaje_de_error(respuesta: requests.Response) -> str:
    """Extrae el motivo legible de una respuesta de error de FastAPI."""
    try:
        detalle = respuesta.json().get("detail")
    except ValueError:
        detalle = None
    if isinstance(detalle, list):  # Errores de validación (422)
        detalle = "; ".join(
            f"{'.'.join(str(p) for p in e.get('loc', [])[1:])}: {e.get('msg', '')}" for e in detalle if isinstance(e, dict)
        )
    if not detalle:
        detalle = respuesta.text[:200] or respuesta.reason
    return f"HTTP {respuesta.status_code} | {detalle}"


# --------------------------------------------------------------------------------------
# Núcleo del agente (compartido por los dos modos)
# --------------------------------------------------------------------------------------

ENVIADA, REINTENTAR, DESCARTAR = "enviada", "reintentar", "descartar"


class Agente:
    """Recoge y envía las métricas. `registrar` recibe cada mensaje para mostrarlo."""

    def __init__(self, url: str, token: str, registrar=print, enviar_servicios: bool = True, docker: bool = True,
                 kubernetes: bool = False, kube_contexto: str | None = None, kube_sistema: bool = False,
                 permitir_acciones: bool = False):
        self._credenciales = (normalizar_url(url), (token or "").strip())
        self.registrar = registrar
        self.enviar_servicios = enviar_servicios
        self.docker = docker
        # Kubernetes solo en el agente que representa al clúster (--kubernetes)
        self.kubernetes = kubernetes
        self.kube_contexto = kube_contexto or None
        self.kube_sistema = kube_sistema
        # Acciones remotas (reiniciar, parar, arrancar): desactivadas salvo que se pidan expresamente
        self.permitir_acciones = permitir_acciones
        self._unidad_propia = acciones.unidad_propia()
        self._ordenes: queue.Queue = queue.Queue()
        self._ordenes_vistas: deque[int] = deque(maxlen=500)
        self._hilo_acciones: threading.Thread | None = None
        self._proximo_informe_servicios = 0.0
        self._avisos: dict[str, str | None] = {}  # Último aviso por fuente, para no repetirlo cada minuto
        self._pausas: dict[str, float] = {}  # Fuentes que no existen en este equipo: hasta cuándo no probar
        self._origenes_informados: list[str] | None = None  # Para avisar cuando cambian las fuentes leídas
        # ¿El backend distingue orígenes (1.3+)? Hasta saberlo solo se envían los del sistema,
        # para que un backend antiguo no mezcle contenedores con servicios del sistema
        self._backend_con_origenes: bool | None = None
        self.comprobaciones: list[dict] = []  # Comprobaciones HTTP recibidas del backend
        self.servicios_actuales: dict[tuple[str, str], dict] = {}  # Último informe, con los datos internos
        self.pendientes: deque[dict] = deque(maxlen=MAX_PENDIENTES)
        self.carpetas = CacheCarpetas()
        self.sesion = requests.Session()
        self.sesion.headers["User-Agent"] = f"smi-agente/{platform.system().lower()}"

    @property
    def configurado(self) -> bool:
        url, token = self._credenciales
        return bool(url and token)

    def actualizar_credenciales(self, url: str, token: str):
        token = (token or "").strip()
        if token != self._credenciales[1] and self.pendientes:
            # Las lecturas guardadas pertenecen al servidor del token anterior
            self.registrar(f"Token cambiado: se descartan {len(self.pendientes)} lecturas pendientes del anterior.")
            self.pendientes.clear()
        self._credenciales = (normalizar_url(url), token)
        self._proximo_informe_servicios = 0.0  # El servidor nuevo recibe la lista en el próximo ciclo
        self._backend_con_origenes = None
        self.comprobaciones = []

    def _post(self, url: str, cuerpo: dict, token: str, sesion: requests.Session | None = None) -> requests.Response:
        """POST al backend sin seguir redirecciones: requests convierte un POST redirigido
        (301/302) en GET y se perdería el envío.

        El servidor cierra las conexiones inactivas a los pocos segundos (uvicorn, a los 5) y el
        agente envía justo cada 5: a veces reutiliza una conexión que se está cerrando y falla
        sin que la petición llegue. En ese caso se repite una vez con una conexión nueva."""
        sesion = sesion or self.sesion
        argumentos = {"json": cuerpo, "headers": {"x-server-token": token},
                      "timeout": TIMEOUT_PETICION, "allow_redirects": False}
        try:
            return sesion.post(url, **argumentos)
        except requests.ConnectionError as error:
            if isinstance(error, requests.Timeout):  # Tiempo agotado al conectar: repetir no ayuda
                raise
            return sesion.post(url, **argumentos)

    def _enviar(self, lectura: dict, con_tiempo: bool) -> tuple[str, str]:
        url, token = self._credenciales
        cuerpo = dict(lectura)
        if not con_tiempo:
            # Lectura en directo: el backend le pone su propia hora (evita relojes desajustados)
            cuerpo.pop("tiempo", None)
        try:
            respuesta = self._post(url, cuerpo, token)
        except requests.Timeout:
            return REINTENTAR, "el backend no responde (tiempo de espera agotado)"
        except requests.ConnectionError:
            return REINTENTAR, f"no se puede conectar con {urlsplit(url).netloc}"
        except requests.RequestException as error:
            return DESCARTAR, f"petición no válida: {error}"

        if respuesta.status_code == 201:
            self._recibir_ordenes(respuesta)
            return ENVIADA, ""
        if respuesta.is_redirect:
            return DESCARTAR, f"la URL redirige a {respuesta.headers.get('location')}: configura esa dirección"
        if respuesta.status_code == 401:
            return DESCARTAR, "token no válido o servidor eliminado. Copia el token desde el panel."
        if respuesta.status_code == 404:
            return DESCARTAR, f"la URL no es la de la API ({url})"
        if respuesta.status_code >= 500 or respuesta.status_code == 429:
            return REINTENTAR, mensaje_de_error(respuesta)
        return DESCARTAR, mensaje_de_error(respuesta)

    def ciclo(self):
        """Una iteración: lee las métricas, las envía y reenvía las pendientes."""
        if not self.configurado:
            self.registrar("⚠ Falta la URL o el token. Abre «Configurar Agente».")
            return

        lectura = recolectar_metricas(self.carpetas)
        resultado, motivo = self._enviar(lectura, con_tiempo=False)

        if resultado == REINTENTAR:
            self.pendientes.append(lectura)
            self.registrar(f"SIN CONEXIÓN | {motivo} | {len(self.pendientes)} lecturas guardadas para reenviar")
            return
        if resultado == DESCARTAR:
            self.registrar(f"ERROR | {motivo}")
            return

        reenviadas = 0
        while self.pendientes and reenviadas < REENVIOS_POR_CICLO:
            resultado_pendiente, motivo = self._enviar(self.pendientes[0], con_tiempo=True)
            if resultado_pendiente == REINTENTAR:
                break
            self.pendientes.popleft()  # Enviada, o rechazada definitivamente
            if resultado_pendiente == ENVIADA:
                reenviadas += 1

        ram_pct = lectura["ram_usage_mb"] / lectura["ram_total_mb"] * 100 if lectura["ram_total_mb"] else 0
        latencia = lectura["network_latency_ms"]
        texto = (
            f"OK | CPU {lectura['cpu_usage_pct']}% | RAM {ram_pct:.1f}% | "
            f"Disco {lectura['disk_usage_pct']}% | Latencia {'—' if latencia is None else f'{latencia} ms'}"
        )
        if reenviadas:
            texto += f" | {reenviadas} pendientes reenviadas"
            if self.pendientes:
                texto += f" (quedan {len(self.pendientes)})"
        self.registrar(texto)
        self.informar_servicios()

    def _avisar_servicios(self, aviso: str | None, fuente: str = "general"):
        """Muestra un aviso sobre los servicios solo cuando cambia (no cada minuto)."""
        if aviso != self._avisos.get(fuente):
            self._avisos[fuente] = aviso
            if aviso:
                self.registrar(f"SERVICIOS | {aviso if fuente == 'general' else f'{fuente}: {aviso}'}")

    def leer_servicios(self) -> tuple[list[dict], list[str]]:
        """Lee todas las fuentes activas. Cada una falla por separado sin afectar a las demás."""
        fuentes = [("sistema", sistema.leer)]
        if self.docker and self._backend_con_origenes:
            fuentes.append(("docker", contenedores.leer))
        if self.kubernetes and self._backend_con_origenes:
            fuentes.append(("kubernetes", lambda: cluster.leer(self.kube_contexto, self.kube_sistema)))

        servicios, origenes = [], []
        for origen, leer in fuentes:
            if time.monotonic() < self._pausas.get(origen, 0):
                continue
            try:
                servicios.extend(leer())
                origenes.append(origen)
                self._avisar_servicios(None, origen)
            except FuenteParada as error:
                origenes.append(origen)  # Leída y vacía: sus vigilados pasan a "no encontrado"
                self._avisar_servicios(str(error), origen)
            except NoInstalado as error:
                self._pausas[origen] = time.monotonic() + PAUSA_SERVICIOS_NO_DISPONIBLES
                if origen != "docker":  # Docker es opcional: si no está instalado no hace falta avisar
                    self._avisar_servicios(f"no se pueden leer: {error}", origen)
            except ServiciosNoDisponibles as error:
                self._avisar_servicios(f"no se pueden leer: {error}", origen)

        if self.comprobaciones and self._backend_con_origenes:
            servicios.extend(comprobaciones.ejecutar_todas(self.comprobaciones))
            origenes.append("http")
        return servicios, origenes

    def informar_servicios(self):
        """Envía la lista completa de servicios, como mucho una vez por minuto."""
        if not self.enviar_servicios or time.monotonic() < self._proximo_informe_servicios:
            return
        self._proximo_informe_servicios = time.monotonic() + INTERVALO_SERVICIOS_SEGUNDOS
        url_metricas, token = self._credenciales
        url = url_servicios(url_metricas)
        if not url:
            self._avisar_servicios("no se envían: la URL de la API no termina en /api/metricas/")
            return

        servicios, origenes = self.leer_servicios()
        if self.permitir_acciones:
            for servicio in servicios:
                disponibles = acciones.anunciables(servicio, self._unidad_propia)
                if disponibles:
                    servicio["acciones"] = disponibles
        self.servicios_actuales = {(s["origen"], s["nombre"]): s for s in servicios}
        # Las claves que empiezan por "_" son de uso interno (p. ej. ids de contenedores)
        cuerpo = {
            "servicios": [{k: v for k, v in s.items() if not k.startswith("_")} for s in servicios],
            "origenes": origenes,
        }
        try:
            respuesta = self._post(url, cuerpo, token)
        except requests.RequestException as error:
            self._avisar_servicios(f"no se pudo enviar la lista ({type(error).__name__})")
            return
        if respuesta.status_code == 404:
            self._proximo_informe_servicios = time.monotonic() + PAUSA_SERVICIOS_NO_DISPONIBLES
            self._avisar_servicios("el backend todavía no admite servicios: actualízalo")
            return
        if respuesta.status_code != 200:
            self._avisar_servicios(mensaje_de_error(respuesta))
            return
        self._avisar_servicios(None)

        try:
            datos = respuesta.json()
            alertas = int(datos.get("alertas", 0))
        except (ValueError, AttributeError, TypeError):
            datos, alertas = {}, 0
        self._procesar_respuesta_servicios(datos if isinstance(datos, dict) else {})

        if origenes != self._origenes_informados or alertas:
            por_origen = {}
            for servicio in servicios:
                por_origen[servicio["origen"]] = por_origen.get(servicio["origen"], 0) + 1
            texto = f"SERVICIOS | {len(servicios)} enviados"
            if len(por_origen) > 1:
                texto += " (" + ", ".join(f"{origen} {n}" for origen, n in por_origen.items()) + ")"
            if alertas:
                texto += f" | {alertas} {'alerta nueva' if alertas == 1 else 'alertas nuevas'} de servicios vigilados"
            self.registrar(texto)
        self._origenes_informados = origenes

    def _procesar_respuesta_servicios(self, datos: dict):
        con_origenes = "comprobaciones" in datos  # Solo los backends 1.3+ devuelven esta clave
        if con_origenes and not self._backend_con_origenes:
            # Recién confirmado: el próximo ciclo ya envía también Docker y las comprobaciones
            self._proximo_informe_servicios = 0.0
        self._backend_con_origenes = con_origenes
        nuevas = comprobaciones.validar(datos.get("comprobaciones"))
        if nuevas != self.comprobaciones:
            if nuevas:
                self.registrar(f"SERVICIOS | {len(nuevas)} comprobaciones HTTP recibidas del panel")
            self.comprobaciones = nuevas
            self._proximo_informe_servicios = 0.0  # Para ver su resultado sin esperar un minuto

    # ----------------------------------------------------------------------------------
    # Acciones remotas: llegan en la respuesta del envío de métricas y se ejecutan en un
    # hilo aparte, para que parar un servicio lento no retrase las métricas
    # ----------------------------------------------------------------------------------
    def _recibir_ordenes(self, respuesta: requests.Response):
        try:
            ordenes = respuesta.json().get("ordenes") or []
        except (ValueError, AttributeError):
            return
        if not isinstance(ordenes, list):
            return
        for orden in ordenes[:10]:
            if isinstance(orden, dict) and isinstance(orden.get("id"), int) and orden["id"] not in self._ordenes_vistas:
                self._ordenes_vistas.append(orden["id"])
                self._ordenes.put(orden)
        if not self._ordenes.empty() and not (self._hilo_acciones and self._hilo_acciones.is_alive()):
            self._hilo_acciones = threading.Thread(target=self._atender_ordenes, name="acciones", daemon=True)
            self._hilo_acciones.start()

    def _atender_ordenes(self):
        with requests.Session() as sesion:
            sesion.headers["User-Agent"] = self.sesion.headers["User-Agent"]
            while True:
                try:
                    orden = self._ordenes.get(timeout=30)
                except queue.Empty:
                    return
                try:
                    self.ejecutar_orden(orden, sesion)
                except Exception as error:  # Un fallo inesperado no debe matar el hilo
                    self.registrar(f"ACCIÓN | error inesperado: {type(error).__name__}: {error}")

    def ejecutar_orden(self, orden: dict, sesion: requests.Session | None = None):
        origen, nombre, accion = orden.get("origen"), orden.get("nombre"), orden.get("accion")
        etiqueta = f"{accion} {nombre if origen == 'sistema' else f'[{origen}] {nombre}'}"
        servicio = self.servicios_actuales.get((origen, nombre))
        if not self.permitir_acciones:
            estado, mensaje = "fallida", "las acciones remotas están desactivadas en este agente"
        elif not servicio:
            estado, mensaje = "fallida", "el servicio no aparece en la última lista del agente"
        elif accion not in servicio.get("acciones", []):
            estado, mensaje = "fallida", "el agente no permite esa acción sobre este servicio"
        else:
            self.registrar(f"ACCIÓN | {etiqueta}: ejecutando...")
            try:
                estado, mensaje = "completada", acciones.ejecutar_accion(servicio, accion, self.kube_contexto)
            except acciones.AccionFallida as error:
                estado, mensaje = "fallida", str(error)
        self.registrar(f"ACCIÓN | {etiqueta}: {estado} | {mensaje}")
        self._proximo_informe_servicios = 0.0  # El panel verá el estado nuevo en el próximo ciclo

        url_metricas, token = self._credenciales
        url = url_resultado_accion(url_metricas, orden["id"])
        if not url:
            return
        for intento in range(3):
            try:
                respuesta = self._post(url, {"estado": estado, "resultado": mensaje}, token, sesion)
            except requests.RequestException:
                time.sleep(5 * (intento + 1))
                continue
            if respuesta.status_code != 200:
                self.registrar(f"ACCIÓN | el backend no aceptó el resultado: {mensaje_de_error(respuesta)}")
            return
        self.registrar("ACCIÓN | no se pudo enviar el resultado al backend")

    def bucle(self, parar: threading.Event, pausado: threading.Event | None = None):
        """Ejecuta ciclos cada INTERVALO_SEGUNDOS hasta que se active `parar`."""
        self.carpetas.iniciar()
        while not parar.is_set():
            inicio = time.monotonic()
            if not (pausado and pausado.is_set()):
                try:
                    self.ciclo()
                except Exception as error:  # Un fallo inesperado no debe matar el agente
                    self.registrar(f"ERROR | {type(error).__name__}: {error}")
            parar.wait(max(0.5, INTERVALO_SEGUNDOS - (time.monotonic() - inicio)))
        self.carpetas.detener()


# --------------------------------------------------------------------------------------
# Arranque con el sistema
# --------------------------------------------------------------------------------------

def _comando_arranque() -> list[str]:
    if getattr(sys, "frozen", False):  # Ejecutable de PyInstaller
        return [sys.executable]
    return [sys.executable, os.path.abspath(__file__)]


def _ruta_autostart_linux() -> str:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "autostart", "smi-agente.desktop")


def arranque_activado() -> bool:
    if ES_WINDOWS:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as clave:
                winreg.QueryValueEx(clave, "SMIAgente")
                return True
        except OSError:
            return False
    return os.path.isfile(_ruta_autostart_linux())


def configurar_arranque(activar: bool):
    """Registra o quita el agente del inicio de sesión (registro en Windows, XDG en Linux)."""
    comando = _comando_arranque()
    if ES_WINDOWS:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE) as clave:
            if activar:
                winreg.SetValueEx(clave, "SMIAgente", 0, winreg.REG_SZ, subprocess.list2cmdline(comando))
            else:
                try:
                    winreg.DeleteValue(clave, "SMIAgente")
                except FileNotFoundError:
                    pass
        return

    ruta = _ruta_autostart_linux()
    if not activar:
        if os.path.exists(ruta):
            os.remove(ruta)
        return
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    exec_linea = " ".join(f'"{parte}"' if " " in parte else parte for parte in comando)
    with open(ruta, "w", encoding="utf-8") as fichero:
        fichero.write(
            "[Desktop Entry]\nType=Application\n"
            f"Name={NOMBRE}\nComment=Envía las métricas de este equipo a SMI\n"
            f"Exec={exec_linea}\nTerminal=false\nX-GNOME-Autostart-enabled=true\n"
        )


# --------------------------------------------------------------------------------------
# Modo sin interfaz
# --------------------------------------------------------------------------------------

def aviso_acciones() -> str:
    texto = "Acciones remotas ACTIVADAS: los administradores pueden reiniciar, parar y arrancar los servicios vigilados."
    if not ES_WINDOWS and hasattr(os, "geteuid") and os.geteuid() != 0:
        texto += " Sin root solo funcionarán las de Docker y Kubernetes (systemd necesita root)."
    return texto


def _credenciales_guardadas() -> tuple[str, str]:
    """Lee la configuración guardada por el modo con interfaz, si PyQt6 está instalado."""
    try:
        from PyQt6.QtCore import QSettings
    except ImportError:
        return "", ""
    ajustes = QSettings(ORGANIZACION_QSETTINGS, APLICACION_QSETTINGS)
    return str(ajustes.value("api_url", "") or ""), str(ajustes.value("token", "") or "")


def _activada(variable: str) -> bool:
    return os.environ.get(variable, "").lower() in ("1", "true", "si", "sí")


def opciones_de_arranque(argumentos) -> dict:
    """Opciones indicadas al arrancar (argumentos o variables de entorno). Valen con y sin interfaz."""
    return {
        "sin_servicios": argumentos.sin_servicios or _activada("SMI_SIN_SERVICIOS"),
        "sin_docker": argumentos.sin_docker or _activada("SMI_SIN_DOCKER"),
        "kubernetes": argumentos.kubernetes or _activada("SMI_KUBERNETES"),
        "kube_contexto": argumentos.kube_contexto or os.environ.get("SMI_KUBE_CONTEXTO") or None,
        "kube_sistema": argumentos.kube_incluir_sistema,
        "permitir_acciones": argumentos.permitir_acciones or _activada("SMI_PERMITIR_ACCIONES"),
    }


def ejecutar_sin_interfaz(argumentos) -> int:
    def registrar(mensaje: str):
        print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {mensaje}", flush=True)

    url = argumentos.url or os.environ.get("SMI_API_URL", "")
    token = argumentos.token or os.environ.get("SMI_TOKEN", "")
    if not (url and token):
        url_guardada, token_guardado = _credenciales_guardadas()
        url, token = url or url_guardada, token or token_guardado
    if not (url and token):
        registrar("Faltan la URL o el token: usa --url y --token, o SMI_API_URL y SMI_TOKEN.")
        return 2

    opciones = opciones_de_arranque(argumentos)
    agente = Agente(
        url, token, registrar, enviar_servicios=not opciones["sin_servicios"], docker=not opciones["sin_docker"],
        kubernetes=opciones["kubernetes"], kube_contexto=opciones["kube_contexto"],
        kube_sistema=opciones["kube_sistema"], permitir_acciones=opciones["permitir_acciones"],
    )
    parar = threading.Event()
    # systemd detiene los servicios con SIGTERM; Ctrl+C envía SIGINT
    for senal in (signal.SIGINT, signal.SIGTERM):
        signal.signal(senal, lambda *_: parar.set())

    registrar(f"{NOMBRE} sin interfaz. Enviando a {normalizar_url(url)} cada {INTERVALO_SEGUNDOS} s.")
    if agente.permitir_acciones:
        registrar(aviso_acciones())
        if not agente.enviar_servicios:
            registrar("Con --sin-servicios el agente no anuncia servicios: el panel no podrá actuar sobre ninguno.")
    agente.bucle(parar)
    registrar("Agente detenido.")
    return 0


# --------------------------------------------------------------------------------------
# Modo con interfaz (bandeja del sistema)
# --------------------------------------------------------------------------------------

def ejecutar_con_interfaz(argumentos) -> int:
    # Importación diferida: el modo sin interfaz no necesita PyQt6
    from PyQt6.QtCore import QSettings, Qt, QThread, pyqtSignal
    from PyQt6.QtGui import QAction
    from PyQt6.QtWidgets import (QApplication, QDialog, QFormLayout, QLabel, QLineEdit, QListWidget, QMenu,
                                 QMessageBox, QPushButton, QStyle, QSystemTrayIcon, QVBoxLayout)

    def proteger_fichero_ajustes(ajustes: QSettings):
        """En Linux/macOS el token se guarda en un fichero de texto: solo lo puede leer su dueño."""
        ruta = ajustes.fileName()
        if not ES_WINDOWS and os.path.isfile(ruta):
            try:
                os.chmod(ruta, stat.S_IRUSR | stat.S_IWUSR)
            except OSError:
                pass

    class VentanaConfiguracion(QDialog):
        """Diálogo para configurar la URL del backend y el token del servidor."""

        def __init__(self, aplicacion):
            super().__init__()
            self.aplicacion = aplicacion
            self.setWindowTitle("Configuración del Agente")
            self.ajustes = aplicacion.ajustes

            layout = QFormLayout()
            self.input_url = QLineEdit(str(self.ajustes.value("api_url", "") or ""))
            self.input_url.setPlaceholderText("https://tu-backend.com/api/metricas/")
            layout.addRow("URL de la API:", self.input_url)

            self.input_token = QLineEdit(str(self.ajustes.value("token", "") or ""))
            self.input_token.setPlaceholderText("Token que muestra el panel al registrar el servidor")
            self.input_token.setEchoMode(QLineEdit.EchoMode.Password)
            layout.addRow("Token de Acceso:", self.input_token)

            ayuda = QLabel("Copia los dos valores desde el panel: Servidores → Añadir Servidor.")
            ayuda.setStyleSheet("color: gray; font-size: 11px;")
            layout.addRow(ayuda)

            boton = QPushButton("Guardar y Aplicar")
            boton.setStyleSheet("background-color: #2563eb; color: white; padding: 5px; border-radius: 3px;")
            boton.clicked.connect(self.guardar)
            layout.addRow(boton)
            self.setLayout(layout)

            # Tamaño fijo: los gestores de ventanas en mosaico (Hyprland, Sway, i3...) muestran
            # flotando y centradas las ventanas de tamaño fijo, en lugar de ocupar toda la pantalla
            self.setFixedSize(460, self.sizeHint().height())

        def guardar(self):
            url = normalizar_url(self.input_url.text())
            token = self.input_token.text().strip()
            if not url or not token:
                QMessageBox.warning(self, "Faltan datos", "La URL y el token son obligatorios.")
                return

            self.ajustes.setValue("api_url", url)
            self.ajustes.setValue("token", token)
            self.ajustes.sync()
            proteger_fichero_ajustes(self.ajustes)
            self.input_url.setText(url)

            # Se aplican al hilo de recolección sin reiniciarlo
            self.aplicacion.agente.actualizar_credenciales(url, token)
            QMessageBox.information(self, "Guardado", f"Configuración guardada.\nLas métricas se enviarán a:\n{url}")
            self.close()
            if not self.aplicacion.recolectando:
                self.aplicacion.iniciar()

    class VentanaHistorial(QDialog):
        """Últimos 50 mensajes del agente."""

        def __init__(self):
            super().__init__()
            self.setWindowTitle("Historial de Recolección")
            # Tamaño fijo para que en gestores en mosaico se muestre como ventana flotante
            self.setFixedSize(560, 400)
            layout = QVBoxLayout()
            self.lista = QListWidget()
            self.lista.setStyleSheet(
                "QListWidget { background-color: #1e1e2e; color: #a6accd; font-family: monospace;"
                " font-size: 12px; border-radius: 5px; padding: 5px; }"
            )
            layout.addWidget(self.lista)
            self.setLayout(layout)
            # Sin bandeja del sistema el historial es la ventana principal: cerrarlo cierra el agente
            self.principal = False

        def keyPressEvent(self, evento):
            # Siendo la ventana principal, un Esc por descuido no debe cerrar el agente (sí la X de la ventana)
            if self.principal and evento.key() == Qt.Key.Key_Escape:
                evento.accept()
                return
            super().keyPressEvent(evento)

        def agregar(self, mensaje: str):
            self.lista.insertItem(0, f"[{datetime.now():%H:%M:%S}] {mensaje}")
            if self.lista.count() > 50:
                self.lista.takeItem(50)

    class HiloRecolector(QThread):
        """Ejecuta el bucle del agente fuera del hilo de la interfaz."""
        nuevo_mensaje = pyqtSignal(str)

        def __init__(self, agente: Agente):
            super().__init__()
            self.agente = agente
            self.parar = threading.Event()
            self.pausado = threading.Event()
            # Los mensajes del núcleo llegan a la interfaz a través de una señal de Qt
            agente.registrar = self.nuevo_mensaje.emit

        def run(self):
            self.nuevo_mensaje.emit("Servicio de recolección iniciado.")
            self.agente.bucle(self.parar, self.pausado)

    class AplicacionBandeja:
        def __init__(self, argumentos):
            self.app = QApplication(sys.argv)
            self.app.setApplicationName(NOMBRE)
            # El agente vive en la bandeja: cerrar una ventana (Esc, la X o «Guardar y Aplicar») no debe
            # cerrarlo, solo «Salir». Qt lo cierra por defecto al cerrarse la última ventana visible.
            self.app.setQuitOnLastWindowClosed(False)
            self.ajustes = QSettings(ORGANIZACION_QSETTINGS, APLICACION_QSETTINGS)
            proteger_fichero_ajustes(self.ajustes)

            # Las opciones de arranque (--permitir-acciones, --sin-docker...) se aplican a esta ejecución
            # por encima de lo guardado; el menú las muestra y sus cambios sí se guardan
            opciones = opciones_de_arranque(argumentos)
            self.agente = Agente(
                str(self.ajustes.value("api_url", "") or ""),
                str(self.ajustes.value("token", "") or ""),
                enviar_servicios=self.ajustes.value("enviar_servicios", True, type=bool)
                and not opciones["sin_servicios"],
                docker=self.ajustes.value("enviar_docker", True, type=bool) and not opciones["sin_docker"],
                kubernetes=opciones["kubernetes"], kube_contexto=opciones["kube_contexto"],
                kube_sistema=opciones["kube_sistema"],
                # Arrancar con --permitir-acciones es un consentimiento expreso, como la opción del menú
                permitir_acciones=self.ajustes.value("permitir_acciones", False, type=bool)
                or opciones["permitir_acciones"],
            )
            self.hilo = HiloRecolector(self.agente)
            self.recolectando = False

            self.ventana_historial = VentanaHistorial()
            self.ventana_config = VentanaConfiguracion(self)
            self.hilo.nuevo_mensaje.connect(self.ventana_historial.agregar)
            self.hilo.nuevo_mensaje.connect(self.actualizar_estado)

            self.icono = QSystemTrayIcon(self.app.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon))
            self.icono.setToolTip(NOMBRE)
            self.menu = QMenu()

            def accion(texto, funcion, marcable=False, marcada=False):
                elemento = QAction(texto, self.menu)
                elemento.setCheckable(marcable)
                elemento.setChecked(marcada)
                (elemento.toggled if marcable else elemento.triggered).connect(funcion)
                self.menu.addAction(elemento)
                return elemento

            self.accion_estado = accion("Detenido", lambda: None)
            self.accion_estado.setEnabled(False)
            self.menu.addSeparator()
            accion("⚙ Configurar Agente", self.mostrar_config)
            accion("📊 Ver historial", self.mostrar_historial)
            self.menu.addSeparator()
            self.accion_iniciar = accion("▶ Iniciar recolección", self.iniciar)
            self.accion_parar = accion("⏸ Pausar recolección", self.parar)
            self.accion_parar.setEnabled(False)
            self.menu.addSeparator()
            accion("Empezar a recoger al abrir el agente", self.cambiar_auto_iniciar, True,
                   self.ajustes.value("auto_iniciar", True, type=bool))
            accion("Abrir el agente al iniciar sesión", self.cambiar_arranque, True, arranque_activado())
            self.accion_servicios = accion("Enviar la lista de servicios", self.cambiar_enviar_servicios, True,
                                           self.agente.enviar_servicios)
            accion("Incluir los contenedores de Docker", self.cambiar_docker, True, self.agente.docker)
            self.accion_acciones = accion("Permitir acciones desde el panel (reiniciar, parar, arrancar)",
                                          self.cambiar_permitir_acciones, True, self.agente.permitir_acciones)
            self.menu.addSeparator()
            accion("✖ Salir", self.salir)

            self.icono.setContextMenu(self.menu)

            if QSystemTrayIcon.isSystemTrayAvailable():
                self.icono.show()
            else:
                # Sin bandeja del sistema (algunos escritorios Wayland): el historial hace de ventana principal
                self.app.setQuitOnLastWindowClosed(True)
                self.ventana_historial.principal = True
                self.mostrar_historial()
                self.ventana_historial.agregar("No hay bandeja del sistema: cierra esta ventana para salir del agente.")

            if self.agente.permitir_acciones:
                self.ventana_historial.agregar(aviso_acciones())
                self.avisar_acciones_sin_servicios()
            if argumentos.url or argumentos.token:
                self.ventana_historial.agregar(
                    "--url y --token solo se usan con --sin-interfaz: con la bandeja se usan los de «Configurar Agente».")

            if not self.agente.configurado:
                self.mostrar_config()
            elif self.ajustes.value("auto_iniciar", True, type=bool):
                self.iniciar()

        def actualizar_estado(self, mensaje: str):
            estado = mensaje.split(" | ")[0][:40]
            if self.hilo.pausado.is_set():
                estado = "Pausado"
            self.accion_estado.setText(f"Estado: {estado}")
            self.icono.setToolTip(f"{NOMBRE} - {estado}")

        def mostrar_config(self):
            self.ventana_config.show()
            self.ventana_config.activateWindow()

        def mostrar_historial(self):
            self.ventana_historial.show()
            self.ventana_historial.activateWindow()

        def iniciar(self):
            self.hilo.pausado.clear()
            if not self.hilo.isRunning():
                self.hilo.start()
            else:
                self.hilo.nuevo_mensaje.emit("--- RECOLECCIÓN REANUDADA ---")
            self.recolectando = True
            self.accion_iniciar.setEnabled(False)
            self.accion_parar.setEnabled(True)

        def parar(self):
            self.hilo.pausado.set()
            self.hilo.nuevo_mensaje.emit("--- RECOLECCIÓN PAUSADA ---")
            self.recolectando = False
            self.accion_iniciar.setEnabled(True)
            self.accion_parar.setEnabled(False)

        def cambiar_enviar_servicios(self, activo: bool):
            self.ajustes.setValue("enviar_servicios", activo)
            self.agente.enviar_servicios = activo
            self.agente._proximo_informe_servicios = 0.0  # Al activarlo, el panel recibe la lista enseguida
            if not activo:
                self.avisar_acciones_sin_servicios()

        def avisar_acciones_sin_servicios(self):
            """Las acciones se anuncian en la lista de servicios: sin ella, el panel no puede pedir ninguna."""
            if not (self.agente.permitir_acciones and not self.agente.enviar_servicios):
                return
            texto = ("Las acciones remotas necesitan «Enviar la lista de servicios»: actívalo en el menú del "
                     "agente o el panel no podrá reiniciar, parar ni arrancar nada.")
            self.ventana_historial.agregar(texto)
            if self.icono.isVisible():
                self.icono.showMessage(NOMBRE, texto, QSystemTrayIcon.MessageIcon.Warning)

        def cambiar_docker(self, activo: bool):
            self.ajustes.setValue("enviar_docker", activo)
            self.agente.docker = activo
            self.agente._proximo_informe_servicios = 0.0

        def cambiar_permitir_acciones(self, activo: bool):
            if activo:
                texto = ("Los administradores de tu empresa podrán reiniciar, parar y arrancar desde el panel los "
                         "servicios vigilados de este equipo. Cada acción queda registrada.")
                if not self.agente.enviar_servicios:
                    texto += "\n\nPara ello se activará también «Enviar la lista de servicios»."
                respuesta = QMessageBox.question(None, NOMBRE, texto + "\n\n¿Activar las acciones remotas?")
                if respuesta != QMessageBox.StandardButton.Yes:
                    self.accion_acciones.blockSignals(True)
                    self.accion_acciones.setChecked(False)
                    self.accion_acciones.blockSignals(False)
                    return
                if not self.agente.enviar_servicios:
                    self.accion_servicios.setChecked(True)  # Llama a cambiar_enviar_servicios y lo guarda
            self.ajustes.setValue("permitir_acciones", activo)
            self.agente.permitir_acciones = activo
            self.agente._proximo_informe_servicios = 0.0
            self.hilo.nuevo_mensaje.emit(aviso_acciones() if activo else "Acciones remotas desactivadas.")

        def cambiar_auto_iniciar(self, activo: bool):
            self.ajustes.setValue("auto_iniciar", activo)

        def cambiar_arranque(self, activo: bool):
            try:
                configurar_arranque(activo)
            except OSError as error:
                QMessageBox.warning(None, NOMBRE, f"No se pudo cambiar el arranque automático:\n{error}")

        def salir(self):
            self.hilo.parar.set()
            if self.hilo.isRunning():
                self.hilo.wait(10000)
            self.ventana_historial.close()
            self.ventana_config.close()
            self.icono.hide()
            self.app.quit()

        def ejecutar(self) -> int:
            return self.app.exec()

    return AplicacionBandeja(argumentos).ejecutar()


def crear_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=f"{NOMBRE}: envía las métricas de este equipo al backend de SMI.")
    parser.add_argument("--sin-interfaz", action="store_true", help="ejecuta sin bandeja del sistema (servidores, systemd)")
    parser.add_argument("--url", help="URL de la API (o variable SMI_API_URL)")
    parser.add_argument("--token", help="token del servidor (o variable SMI_TOKEN)")
    parser.add_argument("--sin-servicios", action="store_true",
                        help="no envía la lista de servicios ni ejecuta comprobaciones (o variable SMI_SIN_SERVICIOS=1)")
    parser.add_argument("--sin-docker", action="store_true",
                        help="no incluye los contenedores de Docker en la lista (o variable SMI_SIN_DOCKER=1)")
    parser.add_argument("--kubernetes", action="store_true",
                        help="informa también de los workloads del clúster con kubectl (o variable SMI_KUBERNETES=1); "
                             "actívalo en un solo agente por clúster")
    parser.add_argument("--kube-contexto", metavar="CONTEXTO",
                        help="contexto del kubeconfig que se usa (o variable SMI_KUBE_CONTEXTO)")
    parser.add_argument("--kube-incluir-sistema", action="store_true",
                        help="incluye los espacios kube-system, kube-public y kube-node-lease")
    parser.add_argument("--permitir-acciones", action="store_true",
                        help="permite reiniciar, parar y arrancar servicios vigilados desde el panel "
                             "(o variable SMI_PERMITIR_ACCIONES=1). Desactivado por defecto")
    return parser


def main(argv: list[str] | None = None) -> int:
    argumentos = crear_parser().parse_args(argv)
    if argumentos.sin_interfaz:
        return ejecutar_sin_interfaz(argumentos)
    # Las opciones también valen con la bandeja (antes se ignoraban sin avisar)
    return ejecutar_con_interfaz(argumentos)


if __name__ == "__main__":
    sys.exit(main())
