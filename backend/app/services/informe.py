"""
Datos de los informes PDF (app/services/pdf_generator.py los dibuja). Para un periodo
(24 horas, 7 o 30 días) y cada servidor:
  - resumen de cada métrica: media, p95, máximo y fracción del tiempo sobre sus límites;
  - disponibilidad: minutos con lecturas y el corte más largo;
  - alertas, servicios vigilados con sus incidencias y particiones de disco;
  - serie para las gráficas, con la banda de lo normal de los umbrales dinámicos;
  - diagnóstico: un motor simbólico de reglas (si-entonces) que convierte todo lo anterior
    en hallazgos con su gravedad y una recomendación.
"""
import math
import statistics
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import case, func, or_
from sqlalchemy.orm import Session

from app.core.tiempo import a_utc, a_utc_sin_zona, ahora_utc
from app.crud import metrica as crud_metrica
from app.crud.alerta import texto_duracion
from app.crud.servicio import ESTADOS_GRAVES, ESTADOS_PROBLEMA, clave_alerta
from app.models.models import Alerta, MetricaHardware, ServicioVigilado, Servidor
from app.services import lineas_base
from app.services.motor_alertas import METRICAS, UNIDAD, expresion_metrica
from app.services.reglas_alerta import limites


@dataclass(frozen=True)
class Periodo:
    clave: str
    nombre: str
    duracion: timedelta
    segundos_serie: int  # tamaño de los intervalos de las gráficas


PERIODOS = {
    "24h": Periodo("24h", "Últimas 24 horas", timedelta(hours=24), 600),
    "7d": Periodo("7d", "Últimos 7 días", timedelta(days=7), 3600),
    "30d": Periodo("30d", "Últimos 30 días", timedelta(days=30), 6 * 3600),
}
SEGUNDOS_P95 = 600  # el p95 se calcula sobre medias de 10 minutos: un pico suelto no lo mueve
FRACCION_CRITICA = 0.05  # más de un 5 % del tiempo por encima del crítico es estado crítico
DISPONIBILIDAD_AVISO = 99.0
DISPONIBILIDAD_CRITICA = 95.0
ORDEN_GRAVEDAD = {"critico": 0, "aviso": 1, "info": 2, "ok": 3}


# -------------------------------------------------------------------
# Formato (lo usan también los textos del PDF)
# -------------------------------------------------------------------
def numero(valor: Optional[float], decimales: int = 1) -> str:
    """'52,9'. Con coma decimal, como en el panel."""
    if valor is None:
        return "—"
    return f"{valor:.{decimales}f}".replace(".", ",")


def valor_metrica(metrica: str, valor: Optional[float]) -> str:
    """'52,9 %' o '120 ms'."""
    if valor is None:
        return "—"
    return f"{numero(valor, 0 if metrica == 'red' else 1)} {UNIDAD[metrica]}"


def porcentaje(fraccion: Optional[float]) -> str:
    return "—" if fraccion is None else f"{numero(fraccion * 100)} %"


def duracion(td: timedelta) -> str:
    """'2 h 5 min', 'menos de 1 min'."""
    origen = datetime(2000, 1, 1, tzinfo=timezone.utc)
    return texto_duracion(origen, origen + td)


# -------------------------------------------------------------------
# Métricas
# -------------------------------------------------------------------
@dataclass
class ResumenMetrica:
    metrica: str
    lecturas: int
    media: Optional[float]
    maximo: Optional[float]
    p95: Optional[float]
    sobre_aviso: Optional[float]  # fracción de las lecturas (0-1)
    sobre_critico: Optional[float]
    aviso: float
    critico: float

    @property
    def estado(self) -> str:
        """sin_datos, ok, aviso o critico."""
        if self.media is None:
            return "sin_datos"
        if self.media >= self.critico or (self.sobre_critico or 0) > FRACCION_CRITICA:
            return "critico"
        if (self.p95 if self.p95 is not None else self.media) >= self.aviso:
            return "aviso"
        return "ok"


def _fraccion(expresion, limite: float):
    # AVG ignora los NULL: la fracción se calcula solo sobre las lecturas con dato
    return func.avg(case((expresion >= limite, 1.0), (expresion.isnot(None), 0.0)))


def _p95(valores: list[float]) -> Optional[float]:
    if not valores:
        return None
    if len(valores) == 1:
        return valores[0]
    return statistics.quantiles(valores, n=20, method="inclusive")[18]


def resumir_metricas(db: Session, servidor: Servidor, inicio: datetime, fin: datetime) -> dict[str, ResumenMetrica]:
    """Una consulta agregada para media, máximo y tiempo sobre los límites; otra para el p95."""
    en_periodo = (
        MetricaHardware.servidor_id == servidor.id,
        MetricaHardware.tiempo > a_utc_sin_zona(inicio),
        MetricaHardware.tiempo <= a_utc_sin_zona(fin),
    )
    columnas = []
    for metrica in METRICAS:
        expresion = expresion_metrica(metrica)
        aviso, critico = limites(servidor, metrica)
        columnas += [func.count(expresion), func.avg(expresion), func.max(expresion),
                     _fraccion(expresion, aviso), _fraccion(expresion, critico)]
    fila = db.query(*columnas).filter(*en_periodo).one()

    intervalo = crud_metrica.expresion_intervalo(db, SEGUNDOS_P95).label("intervalo")
    medias = (
        db.query(intervalo, *[func.avg(expresion_metrica(m)) for m in METRICAS])
        .filter(*en_periodo)
        .group_by(intervalo)
        .all()
    )

    def flotante(valor):
        return None if valor is None else float(valor)

    resumen = {}
    for i, metrica in enumerate(METRICAS):
        lecturas, media, maximo, f_aviso, f_critico = fila[5 * i: 5 * i + 5]
        aviso, critico = limites(servidor, metrica)
        p95 = _p95([float(m[i + 1]) for m in medias if m[i + 1] is not None])
        resumen[metrica] = ResumenMetrica(
            metrica, int(lecturas or 0), flotante(media), flotante(maximo), p95,
            flotante(f_aviso), flotante(f_critico), aviso, critico,
        )
    return resumen


# -------------------------------------------------------------------
# Disponibilidad
# -------------------------------------------------------------------
@dataclass
class Disponibilidad:
    """Minutos del periodo con al menos una lectura (desde la primera lectura si es posterior)."""
    porcentaje: Optional[float]  # None si el servidor nunca ha enviado datos
    minutos_con_datos: int = 0
    minutos_totales: int = 0
    corte_mas_largo: timedelta = timedelta(0)


def disponibilidad(db: Session, servidor: Servidor, inicio: datetime, fin: datetime) -> Disponibilidad:
    primera = db.query(func.min(MetricaHardware.tiempo)).filter(MetricaHardware.servidor_id == servidor.id).scalar()
    if primera is None:
        return Disponibilidad(None)
    desde = max(a_utc(inicio), a_utc(primera))
    if desde >= fin:
        return Disponibilidad(None)

    intervalo = crud_metrica.expresion_intervalo(db, 60).label("minuto")
    minutos = sorted(
        int(fila[0]) for fila in (
            db.query(intervalo)
            .filter(
                MetricaHardware.servidor_id == servidor.id,
                MetricaHardware.tiempo >= a_utc_sin_zona(desde),
                MetricaHardware.tiempo <= a_utc_sin_zona(fin),
            )
            .group_by(intervalo)
            .all()
        )
    )
    totales = max(1, math.ceil((fin - desde).total_seconds() / 60))
    inicio_s, fin_s = desde.timestamp(), fin.timestamp()
    if not minutos:
        return Disponibilidad(0.0, 0, totales, fin - desde)

    # Huecos sin lecturas: antes del primer minuto, entre minutos y después del último
    huecos = [minutos[0] - inicio_s, fin_s - (minutos[-1] + 60)]
    huecos += [b - a - 60 for a, b in zip(minutos, minutos[1:])]
    corte = max(0.0, max(huecos))
    con_datos = min(len(minutos), totales)
    return Disponibilidad(round(100.0 * con_datos / totales, 2), con_datos, totales, timedelta(seconds=int(corte)))


# -------------------------------------------------------------------
# Alertas
# -------------------------------------------------------------------
@dataclass
class AlertaInforme:
    alerta: Alerta
    servidor: str
    inicio: datetime
    fin: Optional[datetime]  # None si sigue activa
    duracion: timedelta  # total (hasta ahora si sigue activa)
    en_periodo: timedelta  # la parte que cae dentro del periodo


@dataclass
class ResumenAlertas:
    lista: list[AlertaInforme] = field(default_factory=list)  # primero las críticas, luego las más recientes

    @property
    def total(self) -> int:
        return len(self.lista)

    def _cuenta(self, condicion) -> int:
        return sum(1 for a in self.lista if condicion(a))

    @property
    def criticas(self) -> int:
        return self._cuenta(lambda a: a.alerta.gravedad == "critico")

    @property
    def avisos(self) -> int:
        return self._cuenta(lambda a: a.alerta.gravedad == "aviso")

    @property
    def activas(self) -> list[AlertaInforme]:
        return [a for a in self.lista if a.fin is None]

    @property
    def anomalias(self) -> int:
        return self._cuenta(lambda a: a.alerta.tipo == "anomalia")

    @property
    def por_tipo(self) -> dict[str, int]:
        cuentas: dict[str, int] = {}
        for a in self.lista:
            cuentas[a.alerta.tipo] = cuentas.get(a.alerta.tipo, 0) + 1
        return cuentas

    @property
    def mas_larga(self) -> Optional[AlertaInforme]:
        return max(self.lista, key=lambda a: a.duracion, default=None)

    @property
    def tiempo_medio_resolucion(self) -> Optional[timedelta]:
        """De las resueltas (sola o a mano); no cuenta las que se cerraron por dejar de vigilarse."""
        resueltas = [a.duracion for a in self.lista if a.fin is not None and a.alerta.resolucion in ("automatica", "manual")]
        if not resueltas:
            return None
        return sum(resueltas, timedelta(0)) / len(resueltas)


def alertas_periodo(db: Session, servidores: list[Servidor], inicio: datetime, fin: datetime) -> ResumenAlertas:
    """
    Alertas que coinciden con el periodo (empezaron antes de su fin y no se habían resuelto
    antes de su inicio). No incluye las del sistema anterior que cerró la migración: eran
    avisos sueltos sin duración.
    """
    if not servidores:
        return ResumenAlertas()
    nombres = {s.id: s.nombre for s in servidores}
    alertas = (
        db.query(Alerta)
        .filter(
            Alerta.servidor_id.in_(list(nombres)),
            Alerta.tiempo <= fin,
            or_(Alerta.resuelta_en.is_(None), Alerta.resuelta_en >= inicio),
            or_(Alerta.resolucion.is_(None), Alerta.resolucion != "migracion"),
        )
        .all()
    )
    lista = []
    for alerta in alertas:
        empieza = a_utc(alerta.tiempo)
        termina = a_utc(alerta.resuelta_en) if alerta.resuelta_en else None
        hasta = termina or fin
        lista.append(AlertaInforme(
            alerta, nombres[alerta.servidor_id], empieza, termina,
            max(timedelta(0), hasta - empieza),
            max(timedelta(0), min(hasta, fin) - max(empieza, inicio)),
        ))
    lista.sort(key=lambda a: a.inicio, reverse=True)
    lista.sort(key=lambda a: ORDEN_GRAVEDAD.get(a.alerta.gravedad, 9))
    return ResumenAlertas(lista)


# -------------------------------------------------------------------
# Servicios vigilados y discos
# -------------------------------------------------------------------
@dataclass
class ServicioInforme:
    servidor: str
    origen: str
    nombre: str
    estado: Optional[str]  # estado actual; None si ya no se vigila o aún no ha informado
    vigilado: bool
    incidencias: int = 0
    con_problemas: timedelta = timedelta(0)

    @property
    def con_problema_ahora(self) -> bool:
        return self.estado in ESTADOS_PROBLEMA


def servicios_periodo(db: Session, servidores: list[Servidor], alertas: ResumenAlertas) -> list[ServicioInforme]:
    """Los vigilados con su estado y, también, los que tuvieron incidencias y ya no se vigilan."""
    nombres = {s.id: s.nombre for s in servidores}
    servicios: dict[tuple, ServicioInforme] = {}
    if nombres:
        for vigilado in db.query(ServicioVigilado).filter(ServicioVigilado.servidor_id.in_(list(nombres))):
            clave = (vigilado.servidor_id, clave_alerta(vigilado.origen, vigilado.nombre))
            servicios[clave] = ServicioInforme(nombres[vigilado.servidor_id], vigilado.origen, vigilado.nombre, vigilado.estado, True)

    for a in alertas.lista:
        if a.alerta.tipo != "servicio":
            continue
        clave = (a.alerta.servidor_id, a.alerta.clave)
        if clave not in servicios:
            _, origen, nombre = (a.alerta.clave.split(":", 2) + ["", ""])[:3]
            servicios[clave] = ServicioInforme(a.servidor, origen or "sistema", nombre or a.alerta.clave, None, False)
        servicios[clave].incidencias += 1
        servicios[clave].con_problemas += a.en_periodo

    return sorted(
        servicios.values(),
        key=lambda s: (-int(s.con_problema_ahora), -s.incidencias, s.servidor, s.origen, s.nombre.lower()),
    )


@dataclass
class DiscoInforme:
    dispositivo: str
    uso: float
    libre_gb: Optional[float]
    estado: str


def discos(db: Session, servidor: Servidor) -> list[DiscoInforme]:
    """Particiones de la última lectura; si el agente no las envía, el disco principal."""
    ultimas = crud_metrica.ultimas_por_servidor(db, [servidor.id])
    if not ultimas:
        return []
    ultima = ultimas[0]
    aviso, critico = limites(servidor, "disco")

    def estado(uso: float) -> str:
        return "critico" if uso >= critico else "aviso" if uso >= aviso else "ok"

    resultado = []
    for disco in ultima.discos_json or []:
        uso = disco.get("usage_pct") if isinstance(disco, dict) else None
        if uso is None:
            continue
        resultado.append(DiscoInforme(str(disco.get("device") or "?"), float(uso), disco.get("free_gb"), estado(float(uso))))
    if not resultado and ultima.disk_usage_pct is not None:
        resultado.append(DiscoInforme("Disco principal", float(ultima.disk_usage_pct), ultima.disk_free_gb or None,
                                      estado(float(ultima.disk_usage_pct))))
    return sorted(resultado, key=lambda d: -d.uso)


# -------------------------------------------------------------------
# Diagnóstico (motor simbólico de reglas)
# -------------------------------------------------------------------
@dataclass
class Hallazgo:
    gravedad: str  # critico, aviso, info u ok
    titulo: str
    texto: str


TITULO = {
    "cpu": ("Uso de CPU crítico", "Uso de CPU elevado"),
    "ram": ("Uso de RAM crítico", "Uso de RAM elevado"),
    "disco": ("Ocupación de disco crítica", "Ocupación de disco elevada"),
    "red": ("Latencia de red crítica", "Latencia de red elevada"),
}
RECOMENDACION = {
    "cpu": "Revisa qué procesos consumen más CPU o valora ampliar la capacidad de cómputo.",
    "ram": "Busca procesos que crecen sin control o fugas de memoria; si el consumo es legítimo, amplía la RAM.",
    "disco": "Libera espacio (registros, copias o imágenes antiguas) o amplía el volumen antes de que se llene.",
    "red": "Revisa la conectividad del servidor, la carga de la red y el destino de las mediciones.",
}


def _lista(nombres: list[str], maximo: int = 4) -> str:
    if len(nombres) <= maximo:
        return ", ".join(nombres)
    return ", ".join(nombres[:maximo]) + f" y {len(nombres) - maximo} más"


def diagnosticar(
    metricas: dict[str, ResumenMetrica],
    disponible: Disponibilidad,
    alertas: ResumenAlertas,
    servicios: list[ServicioInforme],
    particiones: list[DiscoInforme],
) -> list[Hallazgo]:
    """
    Reglas de producción (si-entonces) sobre el resumen del periodo, comparando con los
    límites de aviso y crítico configurados en el servidor. Devuelve los hallazgos de más a
    menos grave; si no hay ninguno, uno que dice que el funcionamiento es estable.
    """
    if disponible.porcentaje is None and all(r.estado == "sin_datos" for r in metricas.values()):
        return [Hallazgo("info", "Sin datos en el periodo",
                         "El agente no ha enviado lecturas en este periodo: no es posible emitir un diagnóstico. "
                         "Comprueba que está instalado y en marcha con el token del servidor.")]
    hallazgos = []

    for metrica, r in metricas.items():
        if metrica == "disco" and particiones:
            continue  # lo dicen mejor las particiones, una a una
        if r.estado == "critico":
            hallazgos.append(Hallazgo("critico", TITULO[metrica][0], (
                f"Media de {valor_metrica(metrica, r.media)} y {porcentaje(r.sobre_critico)} del tiempo por encima del "
                f"límite crítico ({valor_metrica(metrica, r.critico)}); máximo {valor_metrica(metrica, r.maximo)}. "
                f"{RECOMENDACION[metrica]}")))
        elif r.estado == "aviso":
            hallazgos.append(Hallazgo("aviso", TITULO[metrica][1], (
                f"El {porcentaje(r.sobre_aviso)} del tiempo superó el límite de aviso ({valor_metrica(metrica, r.aviso)}); "
                f"p95 de {valor_metrica(metrica, r.p95)} y máximo {valor_metrica(metrica, r.maximo)}. {RECOMENDACION[metrica]}")))

    for disco in particiones:
        if disco.estado == "ok":
            continue
        libre = f" ({numero(disco.libre_gb)} GB libres)" if disco.libre_gb is not None else ""
        hallazgos.append(Hallazgo(
            disco.estado, "Partición casi llena" if disco.estado == "critico" else "Partición con poco espacio",
            f"{disco.dispositivo} está al {numero(disco.uso)} %{libre}. {RECOMENDACION['disco']}"))

    if disponible.porcentaje is not None and disponible.porcentaje < DISPONIBILIDAD_AVISO:
        gravedad = "critico" if disponible.porcentaje < DISPONIBILIDAD_CRITICA else "aviso"
        hallazgos.append(Hallazgo(
            gravedad, "Disponibilidad baja" if gravedad == "critico" else "Cortes en la recepción de datos",
            f"El agente envió datos el {numero(disponible.porcentaje, 2)} % del tiempo (corte más largo: "
            f"{duracion(disponible.corte_mas_largo)}). Comprueba que el servidor y el agente siguen en marcha "
            f"y que tienen conexión con el panel."))

    criticas_activas = [a for a in alertas.activas if a.alerta.gravedad == "critico"]
    if criticas_activas:
        hallazgos.append(Hallazgo(
            "critico", f"{len(criticas_activas)} alerta{'s' if len(criticas_activas) > 1 else ''} crítica"
                       f"{'s' if len(criticas_activas) > 1 else ''} sin resolver",
            _lista([a.alerta.mensaje for a in criticas_activas], 3) + "."))
    if alertas.criticas:
        larga = max((a for a in alertas.lista if a.alerta.gravedad == "critico"), key=lambda a: a.duracion)
        medio = alertas.tiempo_medio_resolucion
        hallazgos.append(Hallazgo(
            "aviso", f"{alertas.criticas} alerta{'s' if alertas.criticas > 1 else ''} crítica"
                     f"{'s' if alertas.criticas > 1 else ''} en el periodo",
            f"La más larga duró {duracion(larga.duracion)}: {larga.alerta.mensaje}."
            + (f" Tiempo medio de resolución de las alertas: {duracion(medio)}." if medio else "")))
    if alertas.anomalias:
        hallazgos.append(Hallazgo(
            "aviso", f"{alertas.anomalias} anomalía{'s' if alertas.anomalias > 1 else ''}",
            "Valores inusuales para la hora (umbrales dinámicos) aunque no llegaran a los límites fijos: "
            "conviene revisar qué cambió en esos momentos."))

    caidos = [s for s in servicios if s.estado in ESTADOS_GRAVES]
    if caidos:
        hallazgos.append(Hallazgo("critico", f"{len(caidos)} servicio{'s' if len(caidos) > 1 else ''} caído"
                                              f"{'s' if len(caidos) > 1 else ''} ahora",
                                  _lista([s.nombre for s in caidos]) + ". Revisa sus registros y reinícialos si procede."))
    con_incidencias = [s for s in servicios if s.incidencias and s not in caidos]
    if con_incidencias:
        hallazgos.append(Hallazgo(
            "aviso", f"{len(con_incidencias)} servicio{'s' if len(con_incidencias) > 1 else ''} con incidencias",
            _lista([f"{s.nombre} ({s.incidencias})" for s in con_incidencias])
            + ". Revisa sus registros para encontrar la causa de los fallos."))

    if not hallazgos:
        hallazgos.append(Hallazgo(
            "ok", "Funcionamiento estable",
            "Las métricas se mantuvieron por debajo de sus límites, el agente envió datos de forma continua y "
            "no hubo alertas críticas ni servicios con incidencias."))
    hallazgos.sort(key=lambda h: ORDEN_GRAVEDAD[h.gravedad])
    return hallazgos


# -------------------------------------------------------------------
# Resúmenes completos
# -------------------------------------------------------------------
@dataclass
class ResumenServidor:
    servidor: Servidor
    periodo: Periodo
    inicio: datetime
    fin: datetime
    metricas: dict[str, ResumenMetrica]
    disponibilidad: Disponibilidad
    alertas: ResumenAlertas
    servicios: list[ServicioInforme]
    discos: list[DiscoInforme]
    hallazgos: list[Hallazgo]
    serie: list[dict] = field(default_factory=list)

    @property
    def estado(self) -> str:
        """El del hallazgo más grave: critico, aviso, info (sin datos) u ok."""
        return self.hallazgos[0].gravedad if self.hallazgos else "ok"


def resumir_servidor(
    db: Session, servidor: Servidor, periodo: Periodo, ahora: Optional[datetime] = None, con_serie: bool = True,
) -> ResumenServidor:
    fin = a_utc(ahora or ahora_utc())
    inicio = fin - periodo.duracion
    metricas = resumir_metricas(db, servidor, inicio, fin)
    disponible = disponibilidad(db, servidor, inicio, fin)
    alertas = alertas_periodo(db, [servidor], inicio, fin)
    servicios = servicios_periodo(db, [servidor], alertas)
    particiones = discos(db, servidor)
    serie = []
    if con_serie:
        serie = crud_metrica.serie_desde(db, [servidor.id], inicio, periodo.segundos_serie)
        if periodo.segundos_serie <= 3600:
            # La banda de lo normal es por hora: con intervalos más largos no tiene sentido
            lineas_base.anadir_bandas(db, servidor, serie)
    hallazgos = diagnosticar(metricas, disponible, alertas, servicios, particiones)
    return ResumenServidor(servidor, periodo, inicio, fin, metricas, disponible, alertas, servicios, particiones,
                           hallazgos, serie)


@dataclass
class ResumenGeneral:
    empresa: str
    periodo: Periodo
    inicio: datetime
    fin: datetime
    servidores: list[ResumenServidor]  # de más a menos grave
    alertas: ResumenAlertas
    servicios: list[ServicioInforme]

    @property
    def online(self) -> int:
        return sum(1 for r in self.servidores if r.servidor.estado == "Online")

    @property
    def disponibilidad_media(self) -> Optional[float]:
        valores = [r.disponibilidad.porcentaje for r in self.servidores if r.disponibilidad.porcentaje is not None]
        return sum(valores) / len(valores) if valores else None

    @property
    def servicios_con_incidencias(self) -> list[ServicioInforme]:
        return [s for s in self.servicios if s.incidencias or s.con_problema_ahora]


def resumir_general(
    db: Session, servidores: list[Servidor], empresa: str, periodo: Periodo, ahora: Optional[datetime] = None,
) -> ResumenGeneral:
    fin = a_utc(ahora or ahora_utc())
    resumenes = [resumir_servidor(db, s, periodo, fin, con_serie=False) for s in servidores]
    resumenes.sort(key=lambda r: (ORDEN_GRAVEDAD[r.estado], r.servidor.nombre.lower()))
    alertas = alertas_periodo(db, servidores, fin - periodo.duracion, fin)
    servicios = servicios_periodo(db, servidores, alertas)
    return ResumenGeneral(empresa, periodo, fin - periodo.duracion, fin, resumenes, alertas, servicios)
