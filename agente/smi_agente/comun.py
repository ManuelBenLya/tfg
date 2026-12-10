"""Utilidades compartidas por las fuentes de servicios."""
import os
import platform
import subprocess

ES_WINDOWS = platform.system().lower() == "windows"
# En Windows, sin esta opción cada comando abriría una ventana de consola desde el agente con interfaz
_SIN_VENTANA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class ServiciosNoDisponibles(Exception):
    """
    Una fuente no se ha podido leer (sin permisos, sin respuesta...). Sus servicios vigilados
    conservan el último estado conocido.
    """


class NoInstalado(ServiciosNoDisponibles):
    """La herramienta que hace falta (systemctl, docker, kubectl) no está en este equipo."""


class FuenteParada(Exception):
    """
    La fuente responde que no hay nada en marcha (p. ej. el servicio de Docker está parado).
    Se informa como leída y vacía: sus servicios vigilados pasan a "no encontrado".
    """


def ejecutar(comando: list[str], timeout: float = 20, entorno_extra: dict | None = None,
             codigos_validos: tuple[int, ...] = (0,)) -> str:
    """
    Ejecuta un comando (lista de argumentos, nunca a través de una shell) y devuelve su salida.
    Cualquier problema se convierte en ServiciosNoDisponibles con un motivo legible.
    """
    entorno = {**os.environ, "LC_ALL": "C", **(entorno_extra or {})}
    try:
        resultado = subprocess.run(comando, capture_output=True, text=True, timeout=timeout, env=entorno,
                                   creationflags=_SIN_VENTANA, encoding="utf-8", errors="replace")
    except FileNotFoundError as error:
        raise NoInstalado(f"{comando[0]} no está instalado") from error
    except subprocess.TimeoutExpired as error:
        raise ServiciosNoDisponibles(f"{comando[0]} no respondió en {timeout:g} s") from error
    except (OSError, subprocess.SubprocessError) as error:
        raise ServiciosNoDisponibles(f"no se pudo ejecutar {comando[0]} ({error})") from error
    if resultado.returncode not in codigos_validos:
        raise ServiciosNoDisponibles(ultima_linea(resultado.stderr or resultado.stdout)
                                     or f"{comando[0]} terminó con el código {resultado.returncode}")
    return resultado.stdout


def ultima_linea(texto: str | None, limite: int = 300) -> str:
    lineas = [linea.strip() for linea in (texto or "").splitlines() if linea.strip()]
    return lineas[-1][:limite] if lineas else ""
