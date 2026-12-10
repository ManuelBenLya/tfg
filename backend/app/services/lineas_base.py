"""
Umbrales dinámicos: qué es normal en cada servidor según la hora.

Cada hora se recalcula la línea base de cada servidor a partir de las medias de 10 minutos
de los últimos 28 días. Las muestras se agrupan en 48 franjas (cada hora del día, por
separado en laborables y en fines de semana, en hora peninsular española) y de cada franja
se guardan los percentiles 5, 50 y 95 de la CPU, la RAM y la latencia.

El límite de lo normal de una franja es q95 + k·(q95 − q50), con un margen mínimo; k depende
de la sensibilidad elegida (alta 0,5, media 1, baja 2). Una franja no se usa:
  - aprendiendo: menos de 30 muestras o de 5 días distintos;
  - irregular: sus valores varían demasiado (q95 − q05 mayor de 50 puntos en CPU y RAM, o de
    300 ms en la latencia). Un servidor que a esa hora unos días está al 5 % y otros al 90 %
    no tiene un "normal" útil: solo lo vigilan los límites fijos;
  - cubierta: el límite aprendido ya llega al límite de aviso fijo, que vigila lo mismo.

Hay anomalía cuando la media de los últimos 10 minutos supera el límite de su franja y además
un mínimo absoluto (CPU 30 %, RAM 50 %, latencia 100 ms), para no avisar de un 2 % que pasa a
un 8 %. Deja de haberla cuando la media baja de la mitad del camino entre q95 y el límite.
"""
import asyncio
import logging
import statistics
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.database import SessionLocal
from app.core.tiempo import a_utc, a_utc_sin_zona, ahora_utc
from app.crud.metrica import expresion_intervalo
from app.models.models import LineaBase, MetricaHardware, Servidor
from app.services.reglas_alerta import limites

logger = logging.getLogger("uvicorn.error")

ZONA_HORARIA = ZoneInfo("Europe/Madrid")
METRICAS_DINAMICAS = ("cpu", "ram", "red")
DIAS_HISTORIAL = 28
SEGUNDOS_MUESTRA = 600  # medias de 10 minutos
LECTURAS_POR_MUESTRA = 6  # una media de 10 minutos con menos lecturas no es representativa
MUESTRAS_MINIMAS = 30
DIAS_MINIMOS = 5
VENTANA_ANOMALIA = timedelta(minutes=10)
COBERTURA_MINIMA = 0.8

FACTOR_SENSIBILIDAD = {"alta": 0.5, "media": 1.0, "baja": 2.0}
MARGEN_MINIMO = {"cpu": 10.0, "ram": 10.0, "red": 50.0}
DISPERSION_IRREGULAR = {"cpu": 50.0, "ram": 50.0, "red": 300.0}
MINIMO_ABSOLUTO = {"cpu": 30.0, "ram": 50.0, "red": 100.0}

INTERVALO_RECALCULO = 3600  # segundos
ESPERA_INICIAL = 120  # segundos


# -------------------------------------------------------------------
# Franjas horarias
# -------------------------------------------------------------------
def franja(momento: datetime) -> int:
    """0-23: hora de un día laborable; 24-47: hora de un sábado o domingo (hora peninsular)."""
    local = a_utc(momento).astimezone(ZONA_HORARIA)
    return local.hour + (24 if local.weekday() >= 5 else 0)


def describir_franja(numero: int) -> str:
    """'los laborables a las 03:00', 'los fines de semana a las 14:00'."""
    dias = "los fines de semana" if numero >= 24 else "los laborables"
    return f"{dias} a las {numero % 24:02d}:00"


# -------------------------------------------------------------------
# Cálculo de la banda de una franja (funciones puras)
# -------------------------------------------------------------------
@dataclass
class Banda:
    q05: float
    q50: float
    q95: float
    muestras: int
    dias: int
    estado: str  # aprendiendo, irregular o lista


def calcular_banda(metrica: str, valores: list[float], dias: int) -> Banda:
    """Percentiles de una franja y si ya se puede usar."""
    if len(valores) >= 2:
        cortes = statistics.quantiles(valores, n=20, method="inclusive")
        q05, q50, q95 = cortes[0], cortes[9], cortes[18]
    else:
        q05 = q50 = q95 = valores[0] if valores else 0.0

    if len(valores) < MUESTRAS_MINIMAS or dias < DIAS_MINIMOS:
        estado = "aprendiendo"
    elif q95 - q05 > DISPERSION_IRREGULAR[metrica]:
        estado = "irregular"
    else:
        estado = "lista"
    return Banda(round(q05, 2), round(q50, 2), round(q95, 2), len(valores), dias, estado)


def limite_normal(metrica: str, q50: float, q95: float, sensibilidad: Optional[str]) -> float:
    """Por encima de esto, el valor es inusual para la franja."""
    factor = FACTOR_SENSIBILIDAD.get(sensibilidad or "media", 1.0)
    return round(q95 + max(factor * (q95 - q50), MARGEN_MINIMO[metrica]), 2)


def estado_efectivo(linea: LineaBase, servidor: Servidor) -> str:
    """El estado guardado, o 'cubierta' si el límite aprendido ya alcanza el límite de aviso."""
    if linea.estado != "lista":
        return linea.estado
    aviso, _ = limites(servidor, linea.metrica)
    if limite_normal(linea.metrica, linea.q50, linea.q95, servidor.sensibilidad) >= aviso:
        return "cubierta"
    return "lista"


def es_anomala(metrica: str, media: Optional[float], q95: float, limite: float) -> Optional[bool]:
    """True si es inusual; False si ha vuelto a lo normal; None en la zona intermedia o sin datos."""
    if media is None:
        return None
    if media > limite and media >= MINIMO_ABSOLUTO[metrica]:
        return True
    if media <= (q95 + limite) / 2:
        return False
    return None


# -------------------------------------------------------------------
# Recálculo periódico
# -------------------------------------------------------------------
def _expresion(metrica: str):
    if metrica == "cpu":
        return MetricaHardware.cpu_usage_pct
    if metrica == "ram":
        return MetricaHardware.ram_usage_mb * 100.0 / func.nullif(MetricaHardware.ram_total_mb, 0)
    return MetricaHardware.network_latency_ms


def recalcular(db: Session, servidor: Servidor, ahora: Optional[datetime] = None) -> int:
    """Recalcula la línea base de un servidor. Devuelve cuántas franjas ha guardado."""
    ahora = ahora or ahora_utc()
    desde = a_utc_sin_zona(ahora - timedelta(days=DIAS_HISTORIAL))
    intervalo = expresion_intervalo(db, SEGUNDOS_MUESTRA).label("intervalo")
    filas = (
        db.query(intervalo, func.count().label("lecturas"), *[func.avg(_expresion(m)).label(m) for m in METRICAS_DINAMICAS])
        .filter(MetricaHardware.servidor_id == servidor.id, MetricaHardware.tiempo >= desde)
        .group_by(intervalo)
        .all()
    )

    valores: dict[tuple[str, int], list[float]] = defaultdict(list)
    dias: dict[tuple[str, int], set] = defaultdict(set)
    for fila in filas:
        if fila.lecturas < LECTURAS_POR_MUESTRA:
            continue
        # El centro del intervalo decide su franja
        momento = datetime.fromtimestamp(int(fila.intervalo) + SEGUNDOS_MUESTRA // 2, tz=timezone.utc)
        numero = franja(momento)
        dia = momento.astimezone(ZONA_HORARIA).date()
        for metrica in METRICAS_DINAMICAS:
            valor = getattr(fila, metrica)
            if valor is not None:
                valores[(metrica, numero)].append(float(valor))
                dias[(metrica, numero)].add(dia)

    db.query(LineaBase).filter(LineaBase.servidor_id == servidor.id).delete(synchronize_session=False)
    for (metrica, numero), lista in valores.items():
        banda = calcular_banda(metrica, lista, len(dias[(metrica, numero)]))
        db.add(LineaBase(
            servidor_id=servidor.id, metrica=metrica, franja=numero, q05=banda.q05, q50=banda.q50, q95=banda.q95,
            muestras=banda.muestras, dias=banda.dias, estado=banda.estado, calculada_en=ahora,
        ))
    db.commit()
    return len(valores)


def recalcular_todas(db: Session) -> None:
    """Recalcula la línea base de todos los servidores con los umbrales dinámicos activados."""
    for servidor in db.query(Servidor).filter(Servidor.anomalias_activas.is_(True)).all():
        try:
            recalcular(db, servidor)
        except Exception as e:
            db.rollback()
            logger.error(f"Error al recalcular la línea base de {servidor.nombre}: {e}")


def _recalcular_todas_bg() -> None:
    db = SessionLocal()
    try:
        recalcular_todas(db)
    finally:
        db.close()


async def bucle_lineas_base() -> None:
    """Tarea de fondo: recalcula las líneas base al poco de arrancar y después cada hora."""
    await asyncio.sleep(ESPERA_INICIAL)
    while True:
        await asyncio.to_thread(_recalcular_todas_bg)
        await asyncio.sleep(INTERVALO_RECALCULO)


# -------------------------------------------------------------------
# Evaluación
# -------------------------------------------------------------------
@dataclass
class Anomalia:
    """Resultado de comparar la media reciente de una métrica con lo normal en su franja."""
    anomala: Optional[bool]
    media: Optional[float]
    linea: LineaBase
    limite: float


def bandas_de_franja(db: Session, servidor: Servidor, momento: datetime) -> dict[str, LineaBase]:
    filas = db.query(LineaBase).filter(LineaBase.servidor_id == servidor.id, LineaBase.franja == franja(momento))
    return {linea.metrica: linea for linea in filas}


def evaluar(db: Session, servidor: Servidor, fin: datetime) -> dict[str, Anomalia]:
    """
    Compara la media de los últimos 10 minutos (hasta `fin`, UTC sin zona) con lo normal en la
    franja actual. Solo devuelve las métricas cuya franja está lista para usarse.
    """
    if not servidor.anomalias_activas:
        return {}
    usables = {
        metrica: linea for metrica, linea in bandas_de_franja(db, servidor, fin).items()
        if estado_efectivo(linea, servidor) == "lista"
    }
    if not usables:
        return {}

    inicio = fin - VENTANA_ANOMALIA
    fila = (
        db.query(func.min(MetricaHardware.tiempo), func.max(MetricaHardware.tiempo),
                 *[func.avg(_expresion(m)) for m in METRICAS_DINAMICAS])
        .filter(MetricaHardware.servidor_id == servidor.id, MetricaHardware.tiempo > inicio, MetricaHardware.tiempo <= fin)
        .one()
    )
    primera, ultima = fila[0], fila[1]
    if primera is None or (ultima - primera) < VENTANA_ANOMALIA * COBERTURA_MINIMA:
        return {}

    medias = dict(zip(METRICAS_DINAMICAS, fila[2:]))
    resultado = {}
    for metrica, linea in usables.items():
        media = None if medias[metrica] is None else float(medias[metrica])
        limite = limite_normal(metrica, linea.q50, linea.q95, servidor.sensibilidad)
        resultado[metrica] = Anomalia(es_anomala(metrica, media, linea.q95, limite), media, linea, limite)
    return resultado


def inicio_anomalia(db: Session, servidor: Servidor, metrica: str, fin: datetime, limite: float) -> datetime:
    """
    Cuándo empezó: la primera lectura por encima del límite después de la última normal de la
    ventana (un pico suelto anterior no cuenta). La ventana de 10 minutos sirve para calcular
    la media, no dice cuándo empezó el problema.
    """
    expresion = _expresion(metrica)
    en_ventana = (
        MetricaHardware.servidor_id == servidor.id,
        MetricaHardware.tiempo > fin - VENTANA_ANOMALIA,
        MetricaHardware.tiempo <= fin,
    )
    ultima_normal = db.query(func.max(MetricaHardware.tiempo)).filter(*en_ventana, expresion <= limite).scalar()
    consulta = db.query(func.min(MetricaHardware.tiempo)).filter(*en_ventana, expresion > limite)
    if ultima_normal is not None:
        consulta = consulta.filter(MetricaHardware.tiempo > ultima_normal)
    return consulta.scalar() or fin - VENTANA_ANOMALIA


# -------------------------------------------------------------------
# Consulta (panel)
# -------------------------------------------------------------------
def _franja_respuesta(linea: LineaBase, servidor: Servidor) -> dict:
    return {
        "metrica": linea.metrica, "franja": linea.franja, "descripcion": describir_franja(linea.franja),
        "estado": estado_efectivo(linea, servidor), "q05": linea.q05, "q50": linea.q50, "q95": linea.q95,
        "limite": limite_normal(linea.metrica, linea.q50, linea.q95, servidor.sensibilidad),
        "muestras": linea.muestras, "dias": linea.dias,
    }


def resumen(db: Session, servidor: Servidor, ahora: Optional[datetime] = None) -> dict:
    """Estado del aprendizaje: lo normal en la franja actual y cuántas franjas hay en cada estado."""
    ahora = ahora or ahora_utc()
    lineas = db.query(LineaBase).filter(LineaBase.servidor_id == servidor.id).all()
    actual = franja(ahora)
    cuentas = {metrica: {"metrica": metrica} for metrica in METRICAS_DINAMICAS}
    for linea in lineas:
        estado = estado_efectivo(linea, servidor)
        cuentas[linea.metrica][estado] = cuentas[linea.metrica].get(estado, 0) + 1
    return {
        "anomalias_activas": servidor.anomalias_activas,
        "sensibilidad": servidor.sensibilidad,
        "calculada_en": max((linea.calculada_en for linea in lineas), default=None),
        "muestras_minimas": MUESTRAS_MINIMAS,
        "dias_minimos": DIAS_MINIMOS,
        "franja_actual": actual,
        "descripcion_franja_actual": describir_franja(actual),
        "actual": [
            _franja_respuesta(linea, servidor)
            for linea in sorted(lineas, key=lambda l: METRICAS_DINAMICAS.index(l.metrica))
            if linea.franja == actual
        ],
        "resumen": list(cuentas.values()),
    }


def anadir_bandas(db: Session, servidor: Servidor, puntos: list[dict]) -> None:
    """Añade a cada punto de la serie la banda de lo normal de su franja, si se usa."""
    if not servidor.anomalias_activas or not puntos:
        return
    bandas = {}
    for linea in db.query(LineaBase).filter(LineaBase.servidor_id == servidor.id):
        if estado_efectivo(linea, servidor) == "lista":
            limite = limite_normal(linea.metrica, linea.q50, linea.q95, servidor.sensibilidad)
            bandas[(linea.metrica, linea.franja)] = (linea.q05, limite)
    if not bandas:
        return
    for punto in puntos:
        numero = franja(punto["tiempo"])
        for metrica in METRICAS_DINAMICAS:
            banda = bandas.get((metrica, numero))
            if banda:
                punto[f"banda_{metrica}_min"], punto[f"banda_{metrica}_max"] = banda
