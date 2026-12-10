"""
Motor de alertas de métricas y de desconexión del agente.

Cada métrica (CPU, RAM, disco y latencia) tiene en cada servidor dos límites, aviso y
crítico, y una duración (alerta_duracion_min). Tras cada lectura se resume la ventana de los
últimos N minutos del servidor en una sola consulta agregada y se decide:
  - crítico o aviso: al menos el 90 % de las lecturas de la ventana superan ese límite. Así un
    pico suelto no alerta y un bajón suelto no esconde un problema sostenido;
  - normal: como mucho el 10 % lo supera. Si había una alerta activa, se resuelve sola;
  - entre medias no se decide nada: lo que haya se mantiene (histéresis, para que no parpadee).
Sin lecturas suficientes (la ventana no está cubierta, p. ej. justo tras arrancar el agente)
tampoco se decide nada.

La alerta de desconexión la abre una tarea periódica (bucle_alertas) cuando un servidor deja
de enviar datos, y se resuelve con su siguiente lectura.

Piezas:
  - decidir() y transicion(): funciones puras, fáciles de probar.
  - evaluar_alertas(): aplica las decisiones con la sesión recibida y notifica.
  - evaluar_alertas_bg(): envoltorio para BackgroundTasks, que abre su propia sesión.
"""
import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import case, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.tiempo import a_utc, a_utc_sin_zona, ahora_utc
from app.crud import alerta as crud_alerta
from app.crud.alerta import EventoAlerta
from app.db.database import SessionLocal
from app.models.models import Alerta, MetricaHardware, Servidor
from app.services import lineas_base
from app.services.notificador import enviar_notificaciones_alerta
from app.services.reglas_alerta import duracion, limites

logger = logging.getLogger("uvicorn.error")

METRICAS = ("cpu", "ram", "disco", "red")
NOMBRE = {"cpu": "CPU", "ram": "RAM", "disco": "Disco", "red": "Latencia de red"}
UNIDAD = {"cpu": "%", "ram": "%", "disco": "%", "red": "ms"}

FRACCION_PARA_ALERTAR = 0.9
FRACCION_PARA_RESOLVER = 0.1
# La ventana está cubierta si sus lecturas abarcan al menos el 80 % de la duración
COBERTURA_MINIMA = 0.8
LECTURAS_MINIMAS = 2

MINUTOS_SIN_CONEXION = 2
INTERVALO_COMPROBACION = 60  # segundos
# Tras arrancar el backend se espera a que los agentes vuelvan a conectar: si la caída fue
# del propio backend, no es que los servidores se hayan desconectado
ESPERA_INICIAL = 180  # segundos


# -------------------------------------------------------------------
# Decisión (funciones puras)
# -------------------------------------------------------------------
@dataclass
class Ventana:
    """Resumen de una métrica en la ventana: lecturas con dato, media y fracción sobre cada límite."""
    lecturas: int
    media: Optional[float]
    fraccion_aviso: Optional[float]
    fraccion_critico: Optional[float]


def decidir(ventana: Ventana, cubierta: bool) -> Optional[str]:
    """'critico', 'aviso', 'normal' o None (sin datos suficientes o en la zona intermedia)."""
    if not cubierta or ventana.lecturas < LECTURAS_MINIMAS or ventana.fraccion_aviso is None:
        return None
    if ventana.fraccion_critico is not None and ventana.fraccion_critico >= FRACCION_PARA_ALERTAR:
        return "critico"
    if ventana.fraccion_aviso >= FRACCION_PARA_ALERTAR:
        return "aviso"
    if ventana.fraccion_aviso <= FRACCION_PARA_RESOLVER:
        return "normal"
    return None


def combinar(nivel_fijo: Optional[str], anomala: Optional[bool], vigilada: bool) -> tuple[Optional[str], str]:
    """
    Nivel de la alerta de una métrica juntando los límites fijos y la detección de anomalías,
    y de qué tipo es. Una anomalía es como mucho un aviso; vuelve a la normalidad cuando los
    límites fijos están en normal y la anomalía ha pasado (o la franja ya no se vigila).
    """
    if nivel_fijo in ("critico", "aviso"):
        return nivel_fijo, "umbral"
    if anomala:
        return "aviso", "anomalia"
    if nivel_fijo == "normal" and (anomala is False or not vigilada):
        return "normal", "umbral"
    return None, "umbral"


def transicion(gravedad_activa: Optional[str], nivel: Optional[str]) -> Optional[str]:
    """Qué hacer con la alerta de una clave: 'abrir', 'escalar', 'mantener', 'resolver' o None."""
    if nivel is None:
        return None
    if nivel == "normal":
        return "resolver" if gravedad_activa else None
    if gravedad_activa is None:
        return "abrir"
    return "escalar" if crud_alerta.sube(gravedad_activa, nivel) else "mantener"


def _formato(metrica: str, valor: float) -> str:
    return f"{valor:.0f} {UNIDAD[metrica]}"


def mensaje_umbral(metrica: str, nivel: str, media: float, limite: float, minutos: int) -> str:
    """'CPU al 97 % durante 5 min (límite crítico: 95 %)'."""
    nombre_limite = "límite crítico" if nivel == "critico" else "límite de aviso"
    if metrica == "red":
        medida = f"{NOMBRE[metrica]} de {_formato(metrica, media)}"
    else:
        medida = f"{NOMBRE[metrica]} al {_formato(metrica, media)}"
    return f"{medida} durante {minutos} min ({nombre_limite}: {_formato(metrica, limite)})"


def mensaje_anomalia(metrica: str, media: float, q95: float, franja: int) -> str:
    """'CPU inusual para la hora: 62 % de media en 10 min (lo normal los laborables a las 03:00: hasta 18 %)'."""
    return (
        f"{NOMBRE[metrica]} inusual para la hora: {_formato(metrica, media)} de media en "
        f"{int(lineas_base.VENTANA_ANOMALIA.total_seconds() // 60)} min "
        f"(lo normal {lineas_base.describir_franja(franja)}: hasta {_formato(metrica, q95)})"
    )


# -------------------------------------------------------------------
# Ventana de lecturas
# -------------------------------------------------------------------
def expresion_metrica(metrica: str):
    """Columna (o cálculo) de cada métrica. La RAM se evalúa en % del total."""
    if metrica == "cpu":
        return MetricaHardware.cpu_usage_pct
    if metrica == "ram":
        return MetricaHardware.ram_usage_mb * 100.0 / func.nullif(MetricaHardware.ram_total_mb, 0)
    if metrica == "disco":
        return MetricaHardware.disk_usage_pct
    return MetricaHardware.network_latency_ms


def _fraccion(expresion, limite: float):
    # AVG ignora los NULL: la fracción se calcula solo sobre las lecturas con dato
    return func.avg(case((expresion >= limite, 1.0), (expresion.isnot(None), 0.0)))


def resumir_ventana(db: Session, servidor: Servidor, inicio: datetime, fin: datetime) -> tuple[bool, dict[str, Ventana]]:
    """
    Una sola consulta agregada sobre las lecturas del servidor en (inicio, fin] (UTC sin zona).
    Devuelve si la ventana está cubierta y el resumen de cada métrica.
    """
    columnas = [func.min(MetricaHardware.tiempo), func.max(MetricaHardware.tiempo)]
    for metrica in METRICAS:
        expresion = expresion_metrica(metrica)
        aviso, critico = limites(servidor, metrica)
        columnas += [func.count(expresion), func.avg(expresion), _fraccion(expresion, aviso), _fraccion(expresion, critico)]

    fila = (
        db.query(*columnas)
        .filter(MetricaHardware.servidor_id == servidor.id, MetricaHardware.tiempo > inicio, MetricaHardware.tiempo <= fin)
        .one()
    )
    primera, ultima = fila[0], fila[1]
    cubierta = (
        primera is not None
        and (ultima - primera).total_seconds() >= COBERTURA_MINIMA * (fin - inicio).total_seconds()
    )

    def numero(valor):
        return None if valor is None else float(valor)

    ventanas = {}
    for i, metrica in enumerate(METRICAS):
        lecturas, media, f_aviso, f_critico = fila[2 + 4 * i: 6 + 4 * i]
        ventanas[metrica] = Ventana(int(lecturas or 0), numero(media), numero(f_aviso), numero(f_critico))
    return cubierta, ventanas


# -------------------------------------------------------------------
# Evaluación tras cada lectura
# -------------------------------------------------------------------
def _aplicar_metricas(db: Session, servidor: Servidor, activas: dict[str, Alerta], ahora: datetime) -> list[EventoAlerta]:
    # La ventana termina en la última lectura del servidor (no en la hora del backend): así no
    # influye que el reloj del servidor vaya algo adelantado o atrasado
    fin = db.query(func.max(MetricaHardware.tiempo)).filter(MetricaHardware.servidor_id == servidor.id).scalar()
    if fin is None:
        return []
    minutos = duracion(servidor)
    inicio = fin - timedelta(minutes=minutos)
    cubierta, ventanas = resumir_ventana(db, servidor, inicio, fin)
    anomalias = lineas_base.evaluar(db, servidor, fin)

    eventos = []
    for metrica in METRICAS:
        ventana = ventanas[metrica]
        anomalia = anomalias.get(metrica)
        nivel, tipo = combinar(decidir(ventana, cubierta), anomalia.anomala if anomalia else None, anomalia is not None)
        alerta = activas.get(metrica)
        accion = transicion(alerta.gravedad if alerta else None, nivel)
        if accion is None:
            continue

        if accion == "resolver":
            eventos.append(crud_alerta.resolver(alerta, texto=f"{NOMBRE[metrica]} vuelve a la normalidad", ahora=ahora))
            continue

        if tipo == "anomalia":
            valor, limite, desde = anomalia.media, anomalia.limite, fin - lineas_base.VENTANA_ANOMALIA
            if accion == "abrir":
                desde = lineas_base.inicio_anomalia(db, servidor, metrica, fin, anomalia.limite)
            mensaje = mensaje_anomalia(metrica, anomalia.media, anomalia.linea.q95, anomalia.linea.franja)
        else:
            aviso, critico = limites(servidor, metrica)
            valor, limite, desde = ventana.media, critico if nivel == "critico" else aviso, inicio
            mensaje = mensaje_umbral(metrica, nivel, ventana.media, limite, minutos)

        if accion == "abrir":
            if crud_alerta.resuelta_a_mano_desde(db, servidor.id, metrica, desde):
                continue
            _, evento = crud_alerta.abrir(
                db, servidor, clave=metrica, tipo=tipo, gravedad=nivel, mensaje=mensaje,
                valor=valor, limite=limite, desde=a_utc(desde), ahora=ahora,
            )
            eventos.append(evento)
        elif accion == "escalar":
            alerta.tipo = tipo
            eventos.append(crud_alerta.escalar(
                alerta, gravedad=nivel, mensaje=mensaje, valor=valor, limite=limite, ahora=ahora,
            ))
        else:  # mantener
            if alerta.gravedad == nivel and alerta.tipo != tipo:
                # Mismo aviso, otro motivo (pasa de inusual a superar el límite fijo, o al revés):
                # se actualiza sin notificar
                alerta.tipo, alerta.mensaje, alerta.limite = tipo, mensaje, limite
            alerta.valor = valor
            alerta.ultima_vez = ahora
    return eventos


def evaluar_alertas(db: Session, servidor_id, ahora: Optional[datetime] = None) -> list[EventoAlerta]:
    """
    Evalúa las métricas recientes del servidor, abre, sube o resuelve sus alertas y envía una
    única notificación con todos los cambios. Devuelve los eventos producidos.
    """
    ahora = ahora or ahora_utc()
    servidor = db.get(Servidor, servidor_id)
    if not servidor:
        return []

    activas = crud_alerta.activas(db, servidor.id)
    eventos = _aplicar_metricas(db, servidor, activas, ahora)

    # El agente vuelve a enviar datos
    conexion = activas.get("conexion")
    if conexion:
        eventos.append(crud_alerta.resolver(conexion, texto="El agente vuelve a enviar datos", ahora=ahora))

    try:
        db.commit()
    except IntegrityError:
        # Otra evaluación simultánea ya abrió la misma alerta (índice único): ella notifica
        db.rollback()
        return []

    if eventos:
        try:
            enviar_notificaciones_alerta(db, servidor, eventos)
        except Exception as e:
            logger.error(f"Error al enviar notificaciones: {e}")
    return eventos


def evaluar_alertas_bg(servidor_id) -> None:
    """Tarea en segundo plano: usa su propia sesión porque se ejecuta tras la respuesta al agente."""
    db = SessionLocal()
    try:
        evaluar_alertas(db, servidor_id)
    except Exception as e:
        logger.error(f"Error al evaluar las alertas del servidor {servidor_id}: {e}")
    finally:
        db.close()


# -------------------------------------------------------------------
# Desconexión del agente (tarea periódica)
# -------------------------------------------------------------------
def comprobar_conexiones(db: Session, ahora: Optional[datetime] = None) -> int:
    """
    Abre la alerta crítica "conexion" de los servidores que llevan más de MINUTOS_SIN_CONEXION
    sin enviar datos (solo si alguna vez enviaron y tienen la alerta activada). Una por cada
    corte: si alguien la resuelve a mano, no se reabre hasta que el agente vuelva y se corte otra vez.
    Devuelve cuántas alertas ha abierto.
    """
    ahora = ahora or ahora_utc()
    limite = a_utc_sin_zona(ahora - timedelta(minutes=MINUTOS_SIN_CONEXION))
    ultimas = (
        db.query(Servidor, func.max(MetricaHardware.tiempo))
        .join(MetricaHardware, MetricaHardware.servidor_id == Servidor.id)
        .filter(Servidor.alerta_desconexion.is_(True))
        .group_by(Servidor.id)
        .having(func.max(MetricaHardware.tiempo) < limite)
        .all()
    )

    abiertas = 0
    for servidor, ultima in ultimas:
        ultima = a_utc(ultima)
        ya_avisada = (
            db.query(Alerta.id)
            .filter(Alerta.servidor_id == servidor.id, Alerta.clave == "conexion", Alerta.tiempo >= ultima)
            .first()
        )
        if ya_avisada:
            continue
        _, evento = crud_alerta.abrir(
            db, servidor, clave="conexion", tipo="conexion", gravedad="critico",
            mensaje="El agente ha dejado de enviar datos", desde=ultima, ahora=ahora,
        )
        evento.texto += f" (último dato hace {crud_alerta.texto_duracion(ultima, ahora)})"
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            continue
        abiertas += 1
        try:
            enviar_notificaciones_alerta(db, servidor, [evento])
        except Exception as e:
            logger.error(f"Error al enviar notificaciones: {e}")
    return abiertas


def _comprobar_conexiones_bg() -> None:
    db = SessionLocal()
    try:
        comprobar_conexiones(db)
    except Exception as e:
        logger.error(f"Error al comprobar la conexión de los agentes: {e}")
    finally:
        db.close()


async def bucle_alertas() -> None:
    """Tarea de fondo: comprueba cada minuto qué agentes han dejado de enviar datos."""
    await asyncio.sleep(ESPERA_INICIAL)
    while True:
        await asyncio.to_thread(_comprobar_conexiones_bg)
        await asyncio.sleep(INTERVALO_COMPROBACION)
