import io
import unicodedata
from datetime import datetime
from zoneinfo import ZoneInfo

from fpdf import FPDF

from app.services.reglas_alerta import limites

ZONA_HORARIA = ZoneInfo("Europe/Madrid")


def _texto_pdf(valor) -> str:
    """
    Las fuentes estándar de FPDF solo admiten Latin-1. Antes un nombre de servidor o un
    email con emojis u otros caracteres fuera de Latin-1 hacía fallar el informe (error 500).
    Se descomponen los acentos raros y lo que no tiene equivalente se sustituye por "?".
    """
    texto = unicodedata.normalize("NFKC", str(valor))
    resultado = []
    for caracter in texto:
        try:
            caracter.encode("latin-1")
            resultado.append(caracter)
        except UnicodeEncodeError:
            base = unicodedata.normalize("NFKD", caracter).encode("latin-1", "ignore").decode("latin-1")
            resultado.append(base or "?")
    return "".join(resultado)


def _fmt(valor, sufijo: str, decimales: int = 1) -> str:
    return "sin datos" if valor is None else f"{valor:.{decimales}f}{sufijo}"


def generar_conclusion_simbolica(metricas: dict, servidor) -> str:
    """
    Motor simbólico basado en reglas de producción (If-Then) que genera un diagnóstico
    textual a partir de las métricas medias y de las reglas de alerta configuradas EN ESTE
    SERVIDOR: >= límite crítico -> riesgo; >= límite de aviso -> aviso preventivo.
    """
    textos = {
        "cpu": ("cpu_avg",
                "La carga media del procesador supera el límite crítico: posible cuello de botella de cómputo.",
                "La CPU trabaja por encima del límite de aviso de forma sostenida."),
        "ram": ("ram_pct_avg",
                "El uso medio de memoria RAM supera el límite crítico: riesgo de inestabilidad o de uso excesivo de swap.",
                "La memoria RAM supera el límite de aviso."),
        "disco": ("disco_avg",
                  "El almacenamiento supera el límite crítico: se requiere limpieza urgente o ampliación del volumen.",
                  "El disco supera el límite de aviso de ocupación."),
        "red": ("red_avg",
                "La latencia media de red supera el límite crítico: revisa la conectividad del nodo.",
                "La latencia de red supera el límite de aviso."),
    }
    reglas = [
        (clave, *limites(servidor, metrica), texto_critico, texto_aviso)
        for metrica, (clave, texto_critico, texto_aviso) in textos.items()
    ]

    if all(metricas.get(clave) is None for clave, *_ in reglas):
        return "No hay métricas de las últimas 24 horas: no es posible emitir un diagnóstico."

    criticos, avisos = [], []
    for clave, aviso, critico, texto_critico, texto_aviso in reglas:
        valor = metricas.get(clave)
        if valor is None:
            continue
        if valor >= critico:
            criticos.append(texto_critico)
        elif valor >= aviso:
            avisos.append(texto_aviso)

    if criticos:
        return "ATENCIÓN: se han detectado los siguientes riesgos: " + " ".join(criticos + avisos)
    if avisos:
        return "El servidor opera por debajo de sus límites críticos, pero conviene vigilarlo: " + " ".join(avisos)
    return "El servidor presenta un rendimiento estable y opera dentro de los parámetros de normalidad."


def crear_reporte_pdf(servidor, metricas_resumen: dict, usuario_email: str) -> io.BytesIO:
    """Genera un PDF en memoria con el informe de rendimiento y diagnóstico del servidor."""
    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)

    def linea(alto, texto, **kwargs):
        pdf.cell(0, alto, _texto_pdf(texto), ln=True, **kwargs)

    pdf.set_font("helvetica", "B", 16)
    linea(10, "SMI - Informe de Rendimiento de Infraestructura", align="C")

    pdf.set_font("helvetica", "", 10)
    linea(5, f"Fecha de generación: {datetime.now(ZONA_HORARIA).strftime('%d/%m/%Y %H:%M')}", align="C")
    linea(5, f"Generado por: {usuario_email}", align="C")
    pdf.ln(10)

    pdf.set_font("helvetica", "B", 12)
    pdf.set_fill_color(240, 240, 240)
    linea(8, " 1. INFORMACIÓN DEL NODO", fill=True)
    pdf.set_font("helvetica", "", 11)
    linea(6, f"Nombre del servidor: {servidor.nombre}")
    linea(6, f"Dirección IP: {servidor.ip_direccion}")
    linea(6, f"Estado actual: {servidor.estado}")
    pdf.ln(5)

    pdf.set_font("helvetica", "B", 12)
    linea(8, " 2. ANÁLISIS DE RECURSOS (MEDIAS DE LAS ÚLTIMAS 24 H)", fill=True)
    pdf.set_font("helvetica", "", 11)

    cpu = metricas_resumen.get("cpu_avg")
    ram_pct = metricas_resumen.get("ram_pct_avg")
    ram_mb = metricas_resumen.get("ram_avg")
    disco = metricas_resumen.get("disco_avg")
    red = metricas_resumen.get("red_avg")

    linea(6, f"Uso medio de CPU: {_fmt(cpu, ' %')} (umbral: {_fmt(servidor.umbral_cpu, ' %')})")
    texto_ram = _fmt(ram_pct, " %")
    if ram_mb is not None:
        texto_ram += f" ({ram_mb:.0f} MB)"
    linea(6, f"Uso medio de RAM: {texto_ram} (umbral: {_fmt(servidor.umbral_ram, ' %')})")
    linea(6, f"Uso medio de disco: {_fmt(disco, ' %')} (umbral: {_fmt(servidor.umbral_disco, ' %')})")
    linea(6, f"Latencia media de red: {_fmt(red, ' ms')} (umbral: {_fmt(servidor.umbral_red, ' ms', 0)})")
    pdf.ln(5)

    pdf.set_font("helvetica", "B", 12)
    linea(8, " 3. DIAGNÓSTICO DEL SISTEMA", fill=True)
    pdf.set_font("helvetica", "", 11)
    pdf.multi_cell(0, 6, _texto_pdf(generar_conclusion_simbolica(metricas_resumen, servidor)))

    # pdf.output(dest='S') devuelve str en FPDF 1.x y bytes en FPDF 2.x
    salida = pdf.output(dest='S')
    pdf_bytes = salida.encode('latin-1') if isinstance(salida, str) else salida
    return io.BytesIO(pdf_bytes)
