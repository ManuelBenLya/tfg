"""
Informes PDF: el de un servidor y el general de la infraestructura (los datos los calcula
app/services/informe.py). Se maquetan con fpdf2 en A4 con las tipografías y los colores del
panel (tema claro). Las gráficas se dibujan como vectores con las primitivas del PDF.
"""
import io
import math
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Optional, Sequence, Union
from zoneinfo import ZoneInfo

from fontTools.ttLib import TTFont
from fpdf import FPDF
from fpdf.enums import MethodReturnValue, XPos, YPos

from app.services.informe import (
    AlertaInforme, Hallazgo, ResumenGeneral, ResumenMetrica, ResumenServidor, ServicioInforme,
    duracion, numero, porcentaje, valor_metrica,
)
from app.services.motor_alertas import NOMBRE

ZONA_HORARIA = ZoneInfo("Europe/Madrid")
FUENTES = Path(__file__).resolve().parent.parent / "assets" / "fonts"
MAX_FILAS_ALERTAS = 40

# Colores del tema claro del panel (frontend/src/app/globals.css)
ACENTO = (3, 105, 161)
TITULO = (14, 18, 24)
TEXTO = (43, 51, 61)
TENUE = (91, 103, 118)
BORDE = (218, 223, 230)
FONDO = (244, 246, 248)
ELEVADO = (236, 240, 244)
COLOR = {"critico": (196, 43, 43), "aviso": (150, 88, 0), "ok": (14, 122, 82), "info": ACENTO, "sin_datos": TENUE}
FONDO_ESTADO = {"critico": (251, 235, 235), "aviso": (252, 244, 228), "ok": (231, 245, 238), "info": (230, 241, 248),
                "sin_datos": FONDO}
ETIQUETA = {"critico": "CRÍTICO", "aviso": "AVISO", "ok": "OK", "info": "INFO", "sin_datos": "SIN DATOS"}
ESTADO_GENERAL = {"critico": "Crítico", "aviso": "Requiere atención", "ok": "Correcto", "info": "Sin datos"}
TIPO_ALERTA = {"umbral": "Métrica", "anomalia": "Anomalía", "servicio": "Servicio", "conexion": "Conexión"}
RESOLUCION = {"automatica": "Se resolvió sola", "manual": "Resuelta a mano", "sin_vigilancia": "Dejó de vigilarse"}
ESTADO_SERVICIO = {
    "activo": ("Activo", "ok"), "degradado": ("Degradado", "aviso"), "fallido": ("Fallido", "critico"),
    "detenido": ("Detenido", "critico"), "no_encontrado": ("No encontrado", "critico"),
    "iniciando": ("Iniciándose", "info"), "deteniendo": ("Deteniéndose", "info"), "recargando": ("Recargando", "info"),
    "pausado": ("Pausado", "aviso"),
}
ORIGEN = {"sistema": "Sistema", "docker": "Docker", "kubernetes": "Kubernetes", "http": "HTTP"}
DIAS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
SERIE = {"cpu": "cpu_usage_pct", "ram": "ram_usage_pct", "red": "network_latency_ms"}


# -------------------------------------------------------------------
# Texto y fechas
# -------------------------------------------------------------------
@lru_cache(maxsize=None)
def _caracteres(fichero: str) -> frozenset:
    return frozenset(TTFont(FUENTES / fichero, lazy=True).getBestCmap())


def _texto_pdf(valor, fichero: str = "Inter-Regular.ttf") -> str:
    """
    Deja solo los caracteres que tiene la fuente: lo demás (emojis, por ejemplo) se cambia por
    su letra base si la tiene o se quita. Antes, un emoji en el nombre de un servidor hacía
    fallar el informe.
    """
    disponibles = _caracteres(fichero)
    resultado = []
    for caracter in unicodedata.normalize("NFKC", str(valor)):
        if ord(caracter) in disponibles:
            resultado.append(caracter)
        else:
            resultado.append("".join(c for c in unicodedata.normalize("NFKD", caracter)
                                     if ord(c) in disponibles and c.isprintable()))
    return " ".join("".join(resultado).split())


def _local(momento: datetime) -> datetime:
    return momento.astimezone(ZONA_HORARIA)


def _fecha_hora(momento: datetime) -> str:
    return _local(momento).strftime("%d/%m/%Y %H:%M")


def _fecha_corta(momento: datetime) -> str:
    return _local(momento).strftime("%d/%m %H:%M")


def _plural(n: int, singular: str, plural: Optional[str] = None) -> str:
    return f"{n} {singular if n == 1 else plural or singular + 's'}"


# -------------------------------------------------------------------
# Documento base
# -------------------------------------------------------------------
@dataclass
class Columna:
    titulo: str
    ancho: float  # 0: el espacio que sobre
    alinear: str = "L"
    mono: bool = False


@dataclass
class Insignia:
    texto: str
    estado: str


@dataclass
class Texto:
    texto: str
    color: tuple = TEXTO
    negrita: bool = False
    secundario: Optional[str] = None  # segunda línea, más pequeña y tenue


Celda = Union[str, Insignia, Texto]


class InformeSMI(FPDF):
    """Documento con la cabecera, el pie y los elementos de diseño de los informes SMI."""

    MARGEN = 14

    def __init__(self, titulo: str, subtitulo: str, usuario_email: str):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.titulo_informe = titulo
        self.subtitulo_informe = subtitulo
        self.pie = f"Generado por {usuario_email} el {_fecha_hora(datetime.now(ZONA_HORARIA))} (hora peninsular)"
        for familia, estilo, fichero in [
            ("Inter", "", "Inter-Regular.ttf"), ("Inter", "B", "Inter-Bold.ttf"),
            ("InterSemi", "", "Inter-SemiBold.ttf"),
            ("Mono", "", "JetBrainsMono-Regular.ttf"), ("Mono", "B", "JetBrainsMono-Bold.ttf"),
        ]:
            self.add_font(familia, estilo, str(FUENTES / fichero))
        self.set_margins(self.MARGEN, 16, self.MARGEN)
        self.c_margin = 0  # los rellenos de las celdas los pone cada elemento
        self.set_auto_page_break(True, margin=17)
        self.set_title(_texto_pdf(f"{titulo} · {subtitulo}"))
        self.set_author("SMI - Sistema de Monitorización de Infraestructura")
        self.set_creator("SMI")
        self.set_lang("es-ES")

    # --- texto ---------------------------------------------------------
    def fuente(self, familia: str = "Inter", estilo: str = "", tam: float = 9, color: tuple = TEXTO):
        self.set_font(familia, estilo, tam)
        self.set_text_color(*color)

    def limpio(self, texto) -> str:
        fichero = "JetBrainsMono-Regular.ttf" if self.font_family == "mono" else "Inter-Regular.ttf"
        return _texto_pdf(texto, fichero)

    def escribir(self, x: float, y: float, texto, ancho: float = 0, alto: float = 4, alinear: str = "L"):
        self.set_xy(x, y)
        self.cell(ancho, alto, self.limpio(texto), align=alinear, new_x=XPos.RIGHT, new_y=YPos.TOP)

    def lineas(self, texto, ancho: float) -> list[str]:
        limpio = self.limpio(texto)
        if not limpio:
            return [""]
        return self.multi_cell(ancho, 4, limpio, dry_run=True, output=MethodReturnValue.LINES)

    def parrafo(self, texto, alto_linea: float = 4.2):
        for linea in self.lineas(texto, self.epw):
            if self.will_page_break(alto_linea):
                self.add_page()
            self.cell(self.epw, alto_linea, linea, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def ancho_texto(self, texto) -> float:
        return self.get_string_width(self.limpio(texto))

    # --- cabecera y pie ------------------------------------------------
    def header(self):
        if self.page_no() == 1:
            return
        self.fuente("Mono", "B", 7.5, ACENTO)
        self.escribir(self.l_margin, 8, "SMI")
        self.fuente("Inter", "", 7.5, TENUE)
        self.escribir(self.l_margin + 8, 8, f"{self.titulo_informe} · {self.subtitulo_informe}", ancho=self.epw - 8)
        self.set_draw_color(*BORDE)
        self.set_line_width(0.2)
        self.line(self.l_margin, 13, self.w - self.r_margin, 13)
        self.set_y(17)

    def footer(self):
        self.set_draw_color(*BORDE)
        self.set_line_width(0.2)
        self.line(self.l_margin, self.h - 12, self.w - self.r_margin, self.h - 12)
        self.fuente("Inter", "", 7, TENUE)
        self.escribir(self.l_margin, self.h - 10.5, self.pie, ancho=self.epw - 30)
        self.fuente("Mono", "", 7, TENUE)
        self.escribir(self.l_margin, self.h - 10.5, f"Página {self.page_no()} de {{nb}}", ancho=self.epw, alinear="R")

    def portada(self, tipo: str, titulo: str, detalle: str, periodo: str, estado: Optional[str] = None):
        """Cabecera grande de la primera página."""
        x, y = self.l_margin, 12
        self.set_fill_color(*ACENTO)
        self.rect(x, y, 2.2, 9, style="F")
        self.fuente("Mono", "B", 13, ACENTO)
        self.escribir(x + 4.5, y + 0.6, "SMI", alto=5)
        self.fuente("Inter", "", 7.5, TENUE)
        self.escribir(x + 4.5, y + 5.4, "Sistema de Monitorización de Infraestructura", alto=3.5)
        self.fuente("Mono", "B", 7.5, TENUE)
        self.escribir(x, y + 1, tipo.upper(), ancho=self.epw, alinear="R")
        self.fuente("Inter", "", 7.5, TENUE)
        self.escribir(x, y + 5.4, periodo, ancho=self.epw, alinear="R", alto=3.5)

        y += 17
        self.fuente("Inter", "B", 19, TITULO)
        for linea in self.lineas(titulo, self.epw - 45)[:2]:
            self.escribir(x, y, linea, alto=8)
            y += 8
        if estado:
            self.insignia(self.w - self.r_margin, y - 6.6, ESTADO_GENERAL.get(estado, estado), estado, derecha=True, tam=7.5)
        self.fuente("Inter", "", 8.5, TENUE)
        self.escribir(x, y + 0.5, detalle, ancho=self.epw)
        self.set_draw_color(*BORDE)
        self.set_line_width(0.2)
        self.line(x, y + 7, self.w - self.r_margin, y + 7)
        self.set_y(y + 11)

    # --- elementos -----------------------------------------------------
    def seccion(self, titulo: str, nota: str = "", alto_minimo: float = 30):
        """Título de sección; si no cabe con algo de contenido debajo, empieza en una página nueva."""
        if self.will_page_break(alto_minimo + 12):
            self.add_page()
        y = self.get_y() + 2
        self.set_fill_color(*ACENTO)
        self.rect(self.l_margin, y + 0.8, 1.2, 4.2, style="F")
        self.fuente("InterSemi", "", 11.5, TITULO)
        self.escribir(self.l_margin + 3.5, y, titulo, alto=6)
        if nota:
            self.fuente("Inter", "", 7, TENUE)
            self.escribir(self.l_margin, y + 1.2, nota, ancho=self.epw, alinear="R")
        self.set_y(y + 9)

    def insignia(self, x: float, y: float, texto: str, estado: str, derecha: bool = False, tam: float = 6.5,
                 fondo: Optional[tuple] = None) -> float:
        """Etiqueta de estado (CRÍTICO, AVISO...). Devuelve su ancho."""
        self.fuente("Mono", "B", tam, COLOR.get(estado, TENUE))
        texto = texto.upper()
        ancho = self.ancho_texto(texto) + 3.2
        alto = tam * 0.3528 + 2
        if derecha:
            x -= ancho
        self.set_fill_color(*(fondo or FONDO_ESTADO.get(estado, FONDO)))
        self.rect(x, y, ancho, alto, style="F", round_corners=True, corner_radius=0.8)
        self.escribir(x, y + 0.15, texto, ancho=ancho, alto=alto, alinear="C")
        return ancho

    def tarjetas(self, tarjetas: list[tuple[str, str, str, str]], alto: float = 21):
        """Fila de tarjetas: (etiqueta, valor, detalle, estado del valor)."""
        separacion = 3.5
        ancho = (self.epw - separacion * (len(tarjetas) - 1)) / len(tarjetas)
        y = self.get_y()
        for i, (etiqueta, valor, detalle, estado) in enumerate(tarjetas):
            x = self.l_margin + i * (ancho + separacion)
            self.set_fill_color(*FONDO)
            self.set_draw_color(*BORDE)
            self.set_line_width(0.2)
            self.rect(x, y, ancho, alto, style="DF", round_corners=True, corner_radius=1.2)
            self.set_fill_color(*COLOR.get(estado, TENUE))
            self.rect(x, y + 3, 0.9, alto - 6, style="F")
            self.fuente("Mono", "", 6.5, TENUE)
            self.escribir(x + 4, y + 3, etiqueta.upper(), ancho=ancho - 6, alto=3)
            self.fuente("Inter", "B", 15, TITULO if estado == "ok" else COLOR.get(estado, TITULO))
            self.escribir(x + 4, y + 7.2, valor, ancho=ancho - 6, alto=7)
            self.fuente("Inter", "", 7, TENUE)
            self.escribir(x + 4, y + 15, detalle, ancho=ancho - 6, alto=3)
        self.set_y(y + alto + 6)

    def hallazgos(self, hallazgos: list[Hallazgo]):
        """Diagnóstico: una caja por hallazgo con el color de su gravedad."""
        for h in hallazgos:
            self.fuente("Inter", "", 8.5, TEXTO)
            lineas = self.lineas(h.texto, self.epw - 9)
            alto = 9 + len(lineas) * 4 + 2.5
            if self.will_page_break(alto):
                self.add_page()
            x, y = self.l_margin, self.get_y()
            self.set_fill_color(*FONDO_ESTADO.get(h.gravedad, FONDO))
            self.rect(x, y, self.epw, alto, style="F", round_corners=True, corner_radius=1.2)
            self.set_fill_color(*COLOR.get(h.gravedad, TENUE))
            self.rect(x, y, 1.1, alto, style="F")
            ancho = self.insignia(x + 4.5, y + 3.2, ETIQUETA.get(h.gravedad, h.gravedad), h.gravedad, fondo=(255, 255, 255))
            self.fuente("InterSemi", "", 9.5, TITULO)
            self.escribir(x + 4.5 + ancho + 2, y + 2.7, h.titulo, ancho=self.epw - ancho - 10, alto=4.5)
            self.fuente("Inter", "", 8.5, TEXTO)
            for i, linea in enumerate(lineas):
                self.set_xy(x + 4.5, y + 8.6 + i * 4)
                self.cell(self.epw - 9, 4, linea)
            self.set_y(y + alto + 2.2)
        self.ln(2)

    def vacio(self, texto: str):
        if self.will_page_break(14):
            self.add_page()
        y = self.get_y()
        self.set_fill_color(*FONDO)
        self.rect(self.l_margin, y, self.epw, 10, style="F", round_corners=True, corner_radius=1.2)
        self.fuente("Inter", "", 8.5, TENUE)
        self.escribir(self.l_margin, y + 3, texto, ancho=self.epw, alinear="C")
        self.set_y(y + 14)

    def tabla(self, columnas: list[Columna], filas: list[list[Celda]], tam: float = 7.8):
        """Tabla con cabecera que se repite al cambiar de página y celdas de varias líneas."""
        libre = self.epw - sum(c.ancho for c in columnas)
        for c in columnas:
            if c.ancho == 0:
                c.ancho = libre
        pad, alto_linea = 1.8, tam * 0.3528 * 1.35

        def cabecera():
            y = self.get_y()
            self.set_fill_color(*ELEVADO)
            self.rect(self.l_margin, y, self.epw, 6.5, style="F")
            self.fuente("Mono", "B", 6.3, TENUE)
            x = self.l_margin
            for c in columnas:
                self.escribir(x + pad, y + 1.6, c.titulo.upper(), ancho=c.ancho - 2 * pad, alto=3.4, alinear=c.alinear)
                x += c.ancho
            self.set_y(y + 6.5)

        def preparar(celda: Celda, columna: Columna) -> tuple[list, float]:
            """Líneas que ocupará la celda y su alto."""
            if isinstance(celda, Insignia):
                return [], 4.6
            texto = celda.texto if isinstance(celda, Texto) else celda
            negrita = "B" if isinstance(celda, Texto) and celda.negrita else ""
            self.fuente("Mono" if columna.mono else "Inter", negrita, tam)
            lineas = self.lineas(texto, columna.ancho - 2 * pad)
            alto = len(lineas) * alto_linea
            if isinstance(celda, Texto) and celda.secundario:
                alto += alto_linea * 0.9
            return lineas, alto

        cabecera()
        for fila in filas:
            preparadas = [preparar(celda, col) for celda, col in zip(fila, columnas)]
            alto = max(a for _, a in preparadas) + 2 * pad
            if self.will_page_break(alto):
                self.add_page()
                cabecera()
            y, x = self.get_y(), self.l_margin
            for celda, col, (lineas, _) in zip(fila, columnas, preparadas):
                if isinstance(celda, Insignia):
                    if col.alinear == "R":
                        self.insignia(x + col.ancho - pad, y + pad, celda.texto, celda.estado, derecha=True)
                    else:
                        self.insignia(x + pad, y + pad, celda.texto, celda.estado)
                else:
                    color = celda.color if isinstance(celda, Texto) else TEXTO
                    negrita = "B" if isinstance(celda, Texto) and celda.negrita else ""
                    self.fuente("Mono" if col.mono else "Inter", negrita, tam, color)
                    for i, linea in enumerate(lineas):
                        self.set_xy(x + pad, y + pad + i * alto_linea)
                        self.cell(col.ancho - 2 * pad, alto_linea, linea, align=col.alinear)
                    if isinstance(celda, Texto) and celda.secundario:
                        self.fuente("Inter", "", tam * 0.85, TENUE)
                        self.escribir(x + pad, y + pad + len(lineas) * alto_linea, celda.secundario,
                                      ancho=col.ancho - 2 * pad, alto=alto_linea * 0.9, alinear=col.alinear)
                x += col.ancho
            self.set_draw_color(*BORDE)
            self.set_line_width(0.15)
            self.line(self.l_margin, y + alto, self.w - self.r_margin, y + alto)
            self.set_y(y + alto)
        self.ln(4)

    def barra(self, x: float, y: float, ancho: float, valor: float, aviso: float, critico: float, estado: str):
        """Barra de uso (0-100 %) con marcas en los límites de aviso y crítico."""
        self.set_fill_color(*ELEVADO)
        self.rect(x, y, ancho, 2.6, style="F", round_corners=True, corner_radius=1.3)
        self.set_fill_color(*(ACENTO if estado == "ok" else COLOR.get(estado, ACENTO)))
        relleno = max(0.0, min(100.0, valor)) / 100 * ancho
        if relleno > 2.6:
            self.rect(x, y, relleno, 2.6, style="F", round_corners=True, corner_radius=1.3)
        elif relleno > 0:
            self.rect(x, y, max(relleno, 0.6), 2.6, style="F")
        for limite, color in ((aviso, COLOR["aviso"]), (critico, COLOR["critico"])):
            if 0 < limite < 100:
                self.set_draw_color(*color)
                self.set_line_width(0.35)
                self.line(x + limite / 100 * ancho, y - 0.8, x + limite / 100 * ancho, y + 3.4)

    # --- gráficas --------------------------------------------------------
    def grafica(self, titulo: str, metrica: str, puntos: list[dict], inicio: datetime, fin: datetime,
                segundos: int, aviso: float, critico: float, alto: float = 42):
        """Serie temporal con la banda de lo normal y los límites de aviso y crítico."""
        clave = SERIE[metrica]
        centro = timedelta(seconds=segundos / 2)
        valores = [(p["tiempo"] + centro, p.get(clave)) for p in puntos]
        bandas = [(p["tiempo"] + centro, p.get(f"banda_{metrica}_min"), p.get(f"banda_{metrica}_max")) for p in puntos]
        con_banda = any(mn is not None for _, mn, _ in bandas)
        if self.will_page_break(alto + 4):
            self.add_page()
        x0, y0 = self.l_margin, self.get_y()
        self.fuente("InterSemi", "", 8.5, TITULO)
        self.escribir(x0, y0, titulo, alto=4)
        self._leyenda(y0, con_banda)

        izq, abajo = 11, 5.5
        px, py, pw, ph = x0 + izq, y0 + 7, self.epw - izq - 1, alto - abajo - 7
        numeros = [v for _, v in valores if v is not None]
        if metrica in ("cpu", "ram"):
            techo = 100.0
        else:
            referencia = max(numeros + [mx for _, _, mx in bandas if mx is not None], default=0.0)
            if aviso <= referencia * 1.6:
                referencia = max(referencia, aviso)
            techo = _techo(referencia * 1.1 or 10)

        def px_t(t: datetime) -> float:
            return px + (t - inicio).total_seconds() / (fin - inicio).total_seconds() * pw

        def py_v(v: float) -> float:
            return py + ph - max(0.0, min(v, techo)) / techo * ph

        self.set_line_width(0.15)
        for i in range(5):
            v = techo * i / 4
            self.set_draw_color(*(BORDE if i else (200, 206, 214)))
            self.line(px, py_v(v), px + pw, py_v(v))
            self.fuente("Mono", "", 6, TENUE)
            etiqueta = numero(v, 0 if float(v).is_integer() else 1) + ("" if metrica == "red" else "%")
            self.escribir(x0, py_v(v) - 1.5, etiqueta, ancho=izq - 1.5, alto=3, alinear="R")
        self._eje_tiempo(py + ph, inicio, fin, px_t)

        if not numeros:
            self.fuente("Inter", "", 8, TENUE)
            self.escribir(px, py + ph / 2 - 2, "Sin lecturas en el periodo", ancho=pw, alinear="C")
            self.set_y(y0 + alto + 4)
            return

        for tramo in _tramos([(t, (mn, mx)) for t, mn, mx in bandas if mn is not None and mx is not None], segundos):
            if len(tramo) < 2:
                continue
            contorno = [(px_t(t), py_v(mx)) for t, (_, mx) in tramo] + [(px_t(t), py_v(mn)) for t, (mn, _) in reversed(tramo)]
            with self.local_context(fill_opacity=0.16):
                self.set_fill_color(*COLOR["ok"])
                self.polygon(contorno, style="F")

        for limite, estado in ((aviso, "aviso"), (critico, "critico")):
            if 0 < limite <= techo:
                self.set_draw_color(*COLOR[estado])
                self.set_line_width(0.3)
                self.set_dash_pattern(dash=1.2, gap=0.9)
                self.line(px, py_v(limite), px + pw, py_v(limite))
                self.set_dash_pattern()

        for tramo in _tramos([(t, v) for t, v in valores if v is not None], segundos):
            linea = [(px_t(t), py_v(v)) for t, v in tramo]
            if len(linea) == 1:
                linea = [(linea[0][0] - 0.3, linea[0][1]), (linea[0][0] + 0.3, linea[0][1])]
            with self.local_context(fill_opacity=0.08):
                self.set_fill_color(*ACENTO)
                self.polygon(linea + [(linea[-1][0], py + ph), (linea[0][0], py + ph)], style="F")
            self.set_draw_color(*ACENTO)
            self.set_line_width(0.35)
            self.polyline(linea)
        self.set_y(y0 + alto + 4)

    def _leyenda(self, y: float, con_banda: bool):
        elementos = [("serie", "media del intervalo")]
        if con_banda:
            elementos.append(("banda", "lo normal a esa hora"))
        elementos += [("aviso", "aviso"), ("critico", "crítico")]
        self.fuente("Inter", "", 6.8, TENUE)
        x = self.w - self.r_margin
        for tipo, texto in reversed(elementos):
            x -= self.ancho_texto(texto)
            self.escribir(x, y + 0.3, texto, alto=3.5)
            x -= 5.5
            if tipo == "banda":
                with self.local_context(fill_opacity=0.25):
                    self.set_fill_color(*COLOR["ok"])
                    self.rect(x, y + 0.9, 4, 2.2, style="F")
            else:
                self.set_draw_color(*(ACENTO if tipo == "serie" else COLOR[tipo]))
                self.set_line_width(0.4 if tipo == "serie" else 0.3)
                if tipo != "serie":
                    self.set_dash_pattern(dash=1, gap=0.7)
                self.line(x, y + 2, x + 4, y + 2)
                self.set_dash_pattern()
            x -= 3

    def _eje_tiempo(self, y: float, inicio: datetime, fin: datetime, px_t):
        dias = (fin - inicio).total_seconds() / 86400
        local_inicio, local_fin = _local(inicio), _local(fin)
        if dias <= 1.5:
            paso = timedelta(hours=3)
            marca = local_inicio.replace(minute=0, second=0, microsecond=0)
            marca += timedelta(hours=(3 - marca.hour % 3) % 3)

            def formato(t):
                return t.strftime("%H:%M")
        else:
            paso = timedelta(days=1 if dias <= 8 else 5)
            marca = local_inicio.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)

            def formato(t):
                return f"{DIAS[t.weekday()]} {t.day}" if dias <= 8 else t.strftime("%d/%m")
        self.fuente("Mono", "", 6, TENUE)
        while marca < local_fin:
            if marca > local_inicio:
                xm = px_t(marca)
                self.set_draw_color(*BORDE)
                self.set_line_width(0.15)
                self.line(xm, y, xm, y + 1)
                self.escribir(xm - 10, y + 1.3, formato(marca), ancho=20, alto=3, alinear="C")
            # Sumar en la zona local y volver a normalizar mantiene las horas en los cambios de hora
            marca = (marca + paso).astimezone(ZONA_HORARIA)


def _techo(valor: float) -> float:
    """Tope del eje igual o mayor que valor, con 4 divisiones de un tamaño 'redondo' (15, 20, 25, 30...)."""
    paso = valor / 4
    potencia = 10 ** math.floor(math.log10(paso))
    for factor in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if potencia * factor >= paso - 1e-9:
            return potencia * factor * 4
    return valor


def _tramos(puntos: Sequence[tuple], segundos: int) -> list[list]:
    """Parte la serie donde faltan intervalos, para no unir los huecos sin datos con una recta."""
    tramos, actual = [], []
    for punto in puntos:
        if actual and (punto[0] - actual[-1][0]).total_seconds() > segundos * 1.5:
            tramos.append(actual)
            actual = []
        actual.append(punto)
    if actual:
        tramos.append(actual)
    return tramos


# -------------------------------------------------------------------
# Secciones compartidas
# -------------------------------------------------------------------
def _periodo_texto(resumen) -> str:
    return f"{_fecha_hora(resumen.inicio)} – {_fecha_hora(resumen.fin)}"


def _celda_metrica(r: ResumenMetrica, valor: Optional[float]) -> Texto:
    if valor is None:
        return Texto("—", TENUE)
    estado = "critico" if valor >= r.critico else "aviso" if valor >= r.aviso else "ok"
    return Texto(valor_metrica(r.metrica, valor), TEXTO if estado == "ok" else COLOR[estado], negrita=estado != "ok")


def _limites(metrica: str, r: ResumenMetrica) -> str:
    def corto(v: float) -> str:
        return numero(v, 0 if float(v).is_integer() else 1)
    return f"{corto(r.aviso)} / {corto(r.critico)} {'ms' if metrica == 'red' else '%'}"


def _color_estado(estado: str) -> tuple:
    return COLOR[estado] if estado in ("aviso", "critico") else TEXTO


def _estado_alerta(a: AlertaInforme) -> Texto:
    if a.fin is None:
        return Texto("Activa", COLOR["critico"] if a.alerta.gravedad == "critico" else COLOR["aviso"], negrita=True,
                     secundario=f"la mira {a.alerta.reconocida_por_email}" if a.alerta.reconocida_por_email else None)
    return Texto(RESOLUCION.get(a.alerta.resolucion, a.alerta.resolucion or "Resuelta"), TENUE)


def _alertas(pdf: InformeSMI, resumen, con_servidor: bool):
    a = resumen.alertas
    pdf.seccion("Alertas del periodo", alto_minimo=25)
    if not a.lista:
        pdf.vacio("No hubo alertas en el periodo.")
        return
    partes = [_plural(a.total, "alerta"), _plural(a.criticas, "crítica"), _plural(a.avisos, "aviso"),
              _plural(len(a.activas), "activa") + " ahora"]
    if a.anomalias:
        partes.append(_plural(a.anomalias, "anomalía"))
    if a.tiempo_medio_resolucion:
        partes.append(f"resolución media {duracion(a.tiempo_medio_resolucion)}")
    if a.mas_larga:
        partes.append(f"la más larga {duracion(a.mas_larga.duracion)}")
    pdf.fuente("Inter", "", 8.5, TEXTO)
    pdf.parrafo(" · ".join(partes) + ".")
    pdf.ln(2)

    columnas = [Columna("Inicio", 23, mono=True), Columna("Gravedad", 18), Columna("Tipo", 17)]
    if con_servidor:
        columnas.append(Columna("Servidor", 30))
    columnas += [Columna("Problema", 0), Columna("Duración", 19, "R", True), Columna("Estado", 26)]
    filas = []
    for x in a.lista[:MAX_FILAS_ALERTAS]:
        fila: list[Celda] = [_fecha_corta(x.inicio), Insignia(ETIQUETA.get(x.alerta.gravedad, x.alerta.gravedad), x.alerta.gravedad),
                             TIPO_ALERTA.get(x.alerta.tipo, x.alerta.tipo)]
        if con_servidor:
            fila.append(x.servidor)
        fila += [x.alerta.mensaje, duracion(x.duracion), _estado_alerta(x)]
        filas.append(fila)
    pdf.tabla(columnas, filas)
    if len(a.lista) > MAX_FILAS_ALERTAS:
        pdf.fuente("Inter", "", 7.5, TENUE)
        pdf.parrafo(f"Y {_plural(len(a.lista) - MAX_FILAS_ALERTAS, 'alerta')} más (se muestran primero las más graves y recientes).")
        pdf.ln(2)


def _servicios(pdf: InformeSMI, servicios: list[ServicioInforme], con_servidor: bool):
    columnas = [Columna("Servidor", 34)] if con_servidor else []
    columnas += [Columna("Servicio", 0, mono=True), Columna("Origen", 19), Columna("Estado actual", 29),
                 Columna("Incidencias", 20, "R", True), Columna("Con problemas", 25, "R", True)]
    filas = []
    for s in servicios:
        sin_estado = "Ya no se vigila" if not s.vigilado else "Sin informe"
        texto, estado = ESTADO_SERVICIO.get(s.estado, (s.estado or sin_estado, "sin_datos"))
        fila: list[Celda] = [s.servidor] if con_servidor else []
        fila += [s.nombre, ORIGEN.get(s.origen, s.origen), Insignia(texto, estado), str(s.incidencias),
                 duracion(s.con_problemas) if s.incidencias else "—"]
        filas.append(fila)
    pdf.tabla(columnas, filas)


def _salida(pdf: FPDF) -> io.BytesIO:
    return io.BytesIO(bytes(pdf.output()))


# -------------------------------------------------------------------
# Informe de un servidor
# -------------------------------------------------------------------
def crear_informe_servidor(resumen: ResumenServidor, usuario_email: str) -> io.BytesIO:
    s = resumen.servidor
    pdf = InformeSMI(f"Informe de {s.nombre}", resumen.periodo.nombre, usuario_email)
    pdf.add_page()
    pdf.portada("Informe de servidor", s.nombre,
                f"IP {s.ip_direccion} · {s.estado} ahora · {_periodo_texto(resumen)} (hora peninsular)",
                resumen.periodo.nombre, resumen.estado)

    d, a = resumen.disponibilidad, resumen.alertas
    con_incidencias = [x for x in resumen.servicios if x.incidencias or x.con_problema_ahora]
    criticas_activas = [x for x in a.activas if x.alerta.gravedad == "critico"]
    pdf.tarjetas([
        ("Disponibilidad", "—" if d.porcentaje is None else f"{numero(d.porcentaje, 2)} %",
         "sin lecturas" if d.porcentaje is None else "sin cortes" if d.corte_mas_largo < timedelta(minutes=2)
         else f"corte más largo: {duracion(d.corte_mas_largo)}",
         "sin_datos" if d.porcentaje is None else "critico" if d.porcentaje < 95 else "aviso" if d.porcentaje < 99 else "ok"),
        ("Alertas", str(a.total), f"{_plural(a.criticas, 'crítica')} · {_plural(a.avisos, 'aviso')}",
         "critico" if a.criticas else "aviso" if a.avisos else "ok"),
        ("Activas ahora", str(len(a.activas)), "sin resolver" if a.activas else "ninguna pendiente",
         "critico" if criticas_activas else "aviso" if a.activas else "ok"),
        ("Servicios vigilados", f"{len(con_incidencias)}/{len(resumen.servicios)}", "con incidencias",
         "critico" if any(x.con_problema_ahora for x in con_incidencias) else "aviso" if con_incidencias else "ok"),
    ])

    pdf.seccion("Diagnóstico y recomendaciones")
    pdf.hallazgos(resumen.hallazgos)

    pdf.seccion("Recursos", "p95: el 95 % del tiempo (medias de 10 min) estuvo por debajo de ese valor", alto_minimo=40)
    columnas = [Columna("Métrica", 0), Columna("Estado", 22), Columna("Media", 19, "R", True),
                Columna("p95", 19, "R", True), Columna("Máximo", 19, "R", True), Columna("Sobre aviso", 21, "R", True),
                Columna("Sobre crítico", 22, "R", True), Columna("Aviso / crítico", 30, "R", True)]
    pdf.tabla(columnas, [
        [Texto(NOMBRE[m], TITULO), Insignia(ETIQUETA[r.estado], r.estado), _celda_metrica(r, r.media),
         _celda_metrica(r, r.p95), _celda_metrica(r, r.maximo), porcentaje(r.sobre_aviso), porcentaje(r.sobre_critico),
         _limites(m, r)]
        for m, r in resumen.metricas.items()
    ])
    intervalo = duracion(timedelta(seconds=resumen.periodo.segundos_serie))
    nota = f"medias cada {intervalo}" + (
        "; la banda verde es lo habitual a esa hora y día" if any("banda_cpu_min" in p for p in resumen.serie) else "")
    pdf.seccion("Evolución en el periodo", nota, alto_minimo=50)
    for metrica, titulo, alto in (("cpu", "CPU · %", 46), ("ram", "RAM · %", 40), ("red", "Latencia de red · ms", 40)):
        r = resumen.metricas[metrica]
        pdf.grafica(titulo, metrica, resumen.serie, resumen.inicio, resumen.fin, resumen.periodo.segundos_serie,
                    r.aviso, r.critico, alto)

    pdf.seccion("Discos", "uso actual de cada partición; las marcas son los límites de aviso y crítico", alto_minimo=20)
    if resumen.discos:
        aviso, critico = resumen.metricas["disco"].aviso, resumen.metricas["disco"].critico
        for disco in resumen.discos:
            if pdf.will_page_break(8):
                pdf.add_page()
            y = pdf.get_y()
            pdf.fuente("Mono", "", 7.8, TEXTO)
            pdf.escribir(pdf.l_margin, y, disco.dispositivo, ancho=56, alto=4)
            pdf.barra(pdf.l_margin + 58, y + 0.8, 82, disco.uso, aviso, critico, disco.estado)
            pdf.fuente("Mono", "B", 7.8, TITULO if disco.estado == "ok" else COLOR[disco.estado])
            pdf.escribir(pdf.l_margin + 142, y, f"{numero(disco.uso)} %", ancho=16, alto=4, alinear="R")
            pdf.fuente("Inter", "", 7.5, TENUE)
            libre = "" if disco.libre_gb is None else f"{numero(disco.libre_gb)} GB libres"
            pdf.escribir(pdf.l_margin + 158, y, libre, ancho=pdf.epw - 158, alto=4, alinear="R")
            pdf.set_y(y + 7)
        pdf.ln(3)
    else:
        pdf.vacio("El agente aún no ha enviado datos de los discos.")

    _alertas(pdf, resumen, con_servidor=False)

    pdf.seccion("Servicios vigilados", alto_minimo=25)
    if resumen.servicios:
        _servicios(pdf, resumen.servicios, con_servidor=False)
    else:
        pdf.vacio("No se vigila ningún servicio en este servidor (se eligen en Servidores).")
    return _salida(pdf)


# -------------------------------------------------------------------
# Informe general
# -------------------------------------------------------------------
def crear_informe_general(resumen: ResumenGeneral, usuario_email: str) -> io.BytesIO:
    pdf = InformeSMI(f"Informe de infraestructura · {resumen.empresa}", resumen.periodo.nombre, usuario_email)
    pdf.add_page()
    peor = resumen.servidores[0].estado if resumen.servidores else "info"
    pdf.portada("Informe de infraestructura", resumen.empresa,
                f"{_plural(len(resumen.servidores), 'servidor', 'servidores')} · {_periodo_texto(resumen)} (hora peninsular)",
                resumen.periodo.nombre, peor)

    a, disp = resumen.alertas, resumen.disponibilidad_media
    incidencias = resumen.servicios_con_incidencias
    offline = len(resumen.servidores) - resumen.online
    pdf.tarjetas([
        ("Servidores online", f"{resumen.online}/{len(resumen.servidores)}",
         "todos conectados" if not offline else f"{offline} sin conexión ahora", "aviso" if offline else "ok"),
        ("Disponibilidad media", "—" if disp is None else f"{numero(disp, 2)} %", "minutos con datos",
         "sin_datos" if disp is None else "critico" if disp < 95 else "aviso" if disp < 99 else "ok"),
        ("Alertas", str(a.total), f"{_plural(a.criticas, 'crítica')} · {_plural(a.avisos, 'aviso')}",
         "critico" if a.criticas else "aviso" if a.avisos else "ok"),
        ("Servicios", str(len(incidencias)), "con incidencias",
         "critico" if any(s.con_problema_ahora for s in incidencias) else "aviso" if incidencias else "ok"),
    ])

    pdf.seccion("Necesitan atención")
    atencion = [r for r in resumen.servidores if r.estado in ("critico", "aviso")]
    if atencion:
        pdf.hallazgos([
            Hallazgo(r.estado, r.servidor.nombre,
                     " · ".join(h.titulo for h in r.hallazgos if h.gravedad in ("critico", "aviso")) + ".")
            for r in atencion
        ])
    else:
        pdf.vacio("Todos los servidores funcionaron con normalidad en el periodo.")

    pdf.seccion("Servidores", "en color, lo que supera el límite de aviso o el crítico de cada servidor")
    columnas = [Columna("Servidor", 0), Columna("Estado", 30), Columna("Disponib.", 17, "R", True),
                Columna("CPU med/máx", 22, "R", True), Columna("RAM med/máx", 22, "R", True),
                Columna("Disco", 14, "R", True), Columna("Latencia", 16, "R", True), Columna("Alertas", 16, "R", True)]
    filas = []
    for r in resumen.servidores:
        m, d = r.metricas, r.disponibilidad.porcentaje
        disco = m["disco"]
        disco_max = max((x.uso for x in r.discos), default=disco.maximo)
        estado_disco = ("ok" if disco_max is None else "critico" if disco_max >= disco.critico
                        else "aviso" if disco_max >= disco.aviso else "ok")
        filas.append([
            Texto(r.servidor.nombre, TITULO, negrita=True, secundario=f"{r.servidor.ip_direccion} · {r.servidor.estado}"),
            Insignia(ESTADO_GENERAL.get(r.estado, r.estado), r.estado),
            Texto("—" if d is None else f"{numero(d, 1)} %",
                  TENUE if d is None else _color_estado("critico" if d < 95 else "aviso" if d < 99 else "ok")),
            Texto(f"{numero(m['cpu'].media, 0)} / {numero(m['cpu'].maximo, 0)} %", _color_estado(m["cpu"].estado)),
            Texto(f"{numero(m['ram'].media, 0)} / {numero(m['ram'].maximo, 0)} %", _color_estado(m["ram"].estado)),
            Texto("—" if disco_max is None else f"{numero(disco_max, 0)} %", _color_estado(estado_disco)),
            Texto(valor_metrica("red", m["red"].media), _color_estado(m["red"].estado)),
            Texto(f"{r.alertas.criticas} / {r.alertas.avisos}",
                  _color_estado("critico" if r.alertas.criticas else "aviso" if r.alertas.avisos else "ok"),
                  secundario="crít. / avisos"),
        ])
    if filas:
        pdf.tabla(columnas, filas, tam=7.5)
    else:
        pdf.vacio("No hay servidores.")

    _alertas(pdf, resumen, con_servidor=True)

    pdf.seccion("Servicios con incidencias", alto_minimo=25)
    if incidencias:
        _servicios(pdf, incidencias, con_servidor=True)
    else:
        pdf.vacio("Ningún servicio vigilado tuvo incidencias en el periodo.")
    return _salida(pdf)
