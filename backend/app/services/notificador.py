import logging
import smtplib
from dataclasses import dataclass
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from zoneinfo import ZoneInfo

import requests

from app.core.cifrado import SecretoIlegible, descifrar
from app.core.config import settings
from app.core.webhooks import es_webhook_discord_valido, es_webhook_slack_valido
from app.crud.alerta import EventoAlerta, servidor_silenciado
from app.models.enums import RolUsuario
from app.models.models import Empresa, Servidor, Usuario

logger = logging.getLogger("uvicorn.error")

NOMBRE_PRODUCTO = "SMI"
# Las fechas de las notificaciones se muestran en hora peninsular española
ZONA_HORARIA = ZoneInfo("Europe/Madrid")


def _fecha_actual() -> str:
    return datetime.now(ZONA_HORARIA).strftime("%d/%m/%Y %H:%M:%S")


# -------------------------------------------------------------------
# CORREO ELECTRÓNICO
# -------------------------------------------------------------------
@dataclass
class ConfigSMTP:
    host: str | None
    port: int
    user: str | None
    password: str | None
    remitente: str | None

    @property
    def completa(self) -> bool:
        return bool(self.host and self.user and self.password)


def configuracion_smtp(empresa: Empresa | None) -> ConfigSMTP:
    """Cascada de configuración SMTP: la de la empresa si la tiene; si no, la global (.env)."""
    if empresa and empresa.smtp_host:
        try:
            password = descifrar(empresa.smtp_password)
        except SecretoIlegible:
            logger.error(
                f"La contraseña SMTP de la empresa '{empresa.nombre}' se cifró con otra SECRET_KEY: "
                "vuelve a introducirla en Ajustes."
            )
            password = None
        return ConfigSMTP(
            host=empresa.smtp_host,
            port=empresa.smtp_port or 587,
            user=empresa.smtp_user,
            password=password,
            remitente=empresa.smtp_from or empresa.smtp_user,
        )
    return ConfigSMTP(
        host=settings.SMTP_HOST,
        port=settings.SMTP_PORT,
        user=settings.SMTP_USER,
        password=settings.SMTP_PASSWORD,
        remitente=settings.SMTP_FROM or settings.SMTP_USER,
    )


def enviar_email(empresa: Empresa | None, destinatario: str, asunto: str, cuerpo: str) -> bool:
    """
    Envía un correo con la configuración SMTP de la empresa (o la global).
    Devuelve True si se envió. Sin configuración SMTP solo se registra en el log (modo simulado).
    """
    config = configuracion_smtp(empresa)
    if not config.completa:
        logger.info(f"[EMAIL SIMULADO] Para: {destinatario} | Asunto: {asunto}\n{cuerpo}")
        return False

    try:
        # Brevo expone una API HTTP alternativa a SMTP, útil cuando el hosting
        # bloquea los puertos SMTP salientes (ej. Render Free Tier)
        if "brevo" in config.host.lower():
            respuesta = requests.post(
                "https://api.brevo.com/v3/smtp/email",
                json={
                    "sender": {"email": config.remitente, "name": f"{NOMBRE_PRODUCTO} Monitor"},
                    "to": [{"email": destinatario}],
                    "subject": asunto,
                    "textContent": cuerpo,
                },
                headers={"api-key": config.password, "Content-Type": "application/json", "accept": "application/json"},
                timeout=10,
            )
            if respuesta.status_code == 201:
                logger.info(f"Correo enviado a {destinatario} (vía API de Brevo)")
                return True
            logger.error(f"Error al enviar correo por la API de Brevo: {respuesta.status_code} - {respuesta.text}")
            return False

        mensaje = MIMEMultipart()
        mensaje["From"] = config.remitente
        mensaje["To"] = destinatario
        mensaje["Subject"] = asunto
        mensaje.attach(MIMEText(cuerpo, "plain", "utf-8"))

        # Puerto 465 usa SSL directo; el resto STARTTLS (negociación sobre texto plano)
        if config.port == 465:
            with smtplib.SMTP_SSL(config.host, config.port, timeout=15) as servidor_smtp:
                servidor_smtp.login(config.user, config.password)
                servidor_smtp.send_message(mensaje)
        else:
            with smtplib.SMTP(config.host, config.port, timeout=15) as servidor_smtp:
                servidor_smtp.starttls()
                servidor_smtp.login(config.user, config.password)
                servidor_smtp.send_message(mensaje)
        logger.info(f"Correo enviado a {destinatario}")
        return True
    except Exception as e:
        logger.error(f"Error al enviar correo electrónico a {destinatario}: {e}")
        return False


# -------------------------------------------------------------------
# NOTIFICACIONES DE ALERTAS
# -------------------------------------------------------------------
# Discord pide el color como entero: rojo, naranja y verde
COLOR_DISCORD = {"CRÍTICO": 15158332, "AVISO": 15105570, "RESUELTA": 3066993}
TITULO = {"CRÍTICO": "🚨 ALERTA CRÍTICA", "AVISO": "⚠️ AVISO", "RESUELTA": "✅ ALERTA RESUELTA"}


def etiqueta_principal(eventos: list[EventoAlerta]) -> str:
    """La más grave del grupo: decide el título, el color y el asunto."""
    etiquetas = {e.etiqueta for e in eventos}
    for etiqueta in ("CRÍTICO", "AVISO", "RESUELTA"):
        if etiqueta in etiquetas:
            return etiqueta
    return "AVISO"


def enviar_notificaciones_alerta(db, servidor: Servidor, eventos: list[EventoAlerta]):
    """
    Distribuye un grupo de eventos de alerta de un servidor por todos los canales configurados
    (Discord, Slack, Email) a los usuarios con permisos sobre el servidor, en un solo mensaje.
    Destinatarios: administradores de la empresa + técnicos asignados al servidor.
    Un servidor en mantenimiento (silenciado) no notifica.
    """
    if not eventos:
        return
    if servidor_silenciado(servidor):
        logger.info(f"Servidor {servidor.nombre} silenciado: no se notifican {len(eventos)} eventos de alerta")
        return

    admins = db.query(Usuario).filter(
        Usuario.empresa_id == servidor.empresa_id,
        Usuario.rol == RolUsuario.ADMIN.value
    ).all()

    tecnicos = db.query(Usuario).join(Usuario.servidores_supervisados).filter(
        Usuario.empresa_id == servidor.empresa_id,
        Usuario.rol == RolUsuario.USUARIO.value,
        Servidor.id == servidor.id
    ).all()

    # Dict comprehension por ID para deduplicar usuarios que sean admin y estén asignados
    usuarios_a_notificar = list({u.id: u for u in (admins + tecnicos)}.values())

    logger.info(f"Notificando {len(eventos)} eventos de alerta a {len(usuarios_a_notificar)} usuarios para el servidor {servidor.nombre}")
    fecha = _fecha_actual()
    principal = etiqueta_principal(eventos)
    titulo = f"{TITULO[principal]} ({NOMBRE_PRODUCTO})"
    detalle = "\n".join(e.linea for e in eventos)
    if principal == "RESUELTA":
        descripcion = f"Se han resuelto alertas del servidor **{servidor.nombre}**."
    else:
        descripcion = f"Se ha detectado un problema en el servidor **{servidor.nombre}**."

    for user in usuarios_a_notificar:
        # Solo dominios oficiales (protección SSRF también para URLs guardadas antes de validar)
        if es_webhook_discord_valido(user.discord_webhook):
            try:
                payload = {
                    "embeds": [
                        {
                            "title": titulo,
                            "description": descripcion,
                            "color": COLOR_DISCORD[principal],
                            "fields": [
                                {"name": "Servidor", "value": servidor.nombre, "inline": True},
                                {"name": "Dirección IP", "value": servidor.ip_direccion, "inline": True},
                                {"name": "Detalle", "value": detalle[:1024], "inline": False},
                                {"name": "Fecha", "value": fecha, "inline": False}
                            ]
                        }
                    ]
                }
                res = requests.post(user.discord_webhook.strip(), json=payload, timeout=5)
                logger.info(f"Notificación de Discord enviada a {user.email} (Status: {res.status_code})")
            except Exception as e:
                logger.error(f"Error al enviar notificación a Discord para {user.email}: {e}")

        if es_webhook_slack_valido(user.slack_webhook):
            try:
                payload = {
                    "text": (
                        f"*{titulo}*\n"
                        f"*Servidor:* {servidor.nombre} (IP: {servidor.ip_direccion})\n"
                        f"*Detalle:*\n{detalle}\n*Fecha:* {fecha}"
                    )
                }
                res = requests.post(user.slack_webhook.strip(), json=payload, timeout=5)
                logger.info(f"Notificación de Slack enviada a {user.email} (Status: {res.status_code})")
            except Exception as e:
                logger.error(f"Error al enviar notificación a Slack para {user.email}: {e}")

        if user.recibir_alertas_email is not False:
            cuerpo = (
                f"{NOMBRE_PRODUCTO} - Sistema de Monitorización de Infraestructura\n\n"
                f"{descripcion.replace('**', '')}\n\n"
                f"Servidor: {servidor.nombre}\n"
                f"IP: {servidor.ip_direccion}\n"
                f"Fecha: {fecha}\n\n"
                f"{detalle}\n\n"
                "Accede al panel de control para más detalles.\n"
            )
            enviar_email(servidor.empresa, user.email, f"[{principal}] {NOMBRE_PRODUCTO}: {servidor.nombre}", cuerpo)
