"""
Limitador de intentos en memoria (ventana deslizante).

Protege el login contra ataques de fuerza bruta: tras N intentos fallidos en la ventana
configurada se responde 429 hasta que caduque el intento más antiguo.

Se guarda en memoria del proceso: suficiente para una única instancia del backend (Render
gratuito). Con varias instancias habría que llevarlo a un almacén compartido (p. ej. Redis).
"""
import threading
import time
from collections import defaultdict, deque


class LimitadorIntentos:
    def __init__(self) -> None:
        self._fallos: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def _limpiar(self, clave: str, ventana: float, ahora: float) -> deque:
        fallos = self._fallos[clave]
        while fallos and ahora - fallos[0] >= ventana:
            fallos.popleft()
        return fallos

    def segundos_bloqueo(self, clave: str, maximo: int, ventana: float) -> int:
        """0 si se permite otro intento; si no, segundos que faltan para poder reintentar."""
        ahora = time.monotonic()
        with self._lock:
            fallos = self._limpiar(clave, ventana, ahora)
            if len(fallos) < maximo:
                return 0
            return max(1, int(ventana - (ahora - fallos[0])) + 1)

    def registrar_fallo(self, clave: str) -> None:
        with self._lock:
            self._fallos[clave].append(time.monotonic())

    def reiniciar(self, clave: str | None = None) -> None:
        with self._lock:
            if clave is None:
                self._fallos.clear()
            else:
                self._fallos.pop(clave, None)


limitador = LimitadorIntentos()
