import requests
import smtplib
import logging
from datetime import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from app.core.config import settings
from app.core.webhooks import es_webhook_discord_valido, es_webhook_slack_valido
from app.models.enums import RolUsuario
from app.models.models import Usuario, Servidor

logger = logging.getLogger("uvicorn.error")

def enviar_notificaciones_alerta(db, servidor: Servidor, mensaje: str):
    """
    Distribuye notificaciones de alerta por todos los canales configurados
    (Discord, Slack, Email) a los usuarios con permisos sobre el servidor.
    Destinatarios: administradores de la empresa + técnicos asignados al servidor.
    """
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

    logger.info(f"Notificando alerta a {len(usuarios_a_notificar)} usuarios para el servidor {servidor.nombre}")

    for user in usuarios_a_notificar:
        # Solo dominios oficiales (protección SSRF también para URLs guardadas antes de validar)
        if es_webhook_discord_valido(user.discord_webhook):
            try:
                payload = {
                    "embeds": [
                        {
                            "title": "🚨 ALERTA DE INFRAESTRUCTURA (SITEM)",
                            "description": f"Se ha detectado una anomalía en el servidor **{servidor.nombre}**.",
                            "color": 15158332,
                            "fields": [
                                {"name": "Servidor", "value": servidor.nombre, "inline": True},
                                {"name": "Dirección IP", "value": servidor.ip_direccion, "inline": True},
                                {"name": "Detalle", "value": mensaje, "inline": False},
                                {"name": "Fecha", "value": datetime.now().strftime("%d/%m/%Y %H:%M:%S"), "inline": False}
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
                    "text": f"🚨 *ALERTA DE INFRAESTRUCTURA (SITEM)* 🚨\n*Servidor:* {servidor.nombre} (IP: {servidor.ip_direccion})\n*Detalle:* {mensaje}\n*Fecha:* {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}"
                }
                res = requests.post(user.slack_webhook.strip(), json=payload, timeout=5)
                logger.info(f"Notificación de Slack enviada a {user.email} (Status: {res.status_code})")
            except Exception as e:
                logger.error(f"Error al enviar notificación a Slack para {user.email}: {e}")

        if user.recibir_alertas_email is not False:
            empresa = servidor.empresa
            
            # Cascada de configuración SMTP: empresa > global (.env) > por defecto
            smtp_host = empresa.smtp_host if (empresa and empresa.smtp_host) else getattr(settings, "SMTP_HOST", None)
            smtp_port = empresa.smtp_port if (empresa and empresa.smtp_port) else getattr(settings, "SMTP_PORT", 587)
            smtp_user = empresa.smtp_user if (empresa and empresa.smtp_user) else getattr(settings, "SMTP_USER", None)
            smtp_password = empresa.smtp_password if (empresa and empresa.smtp_password) else getattr(settings, "SMTP_PASSWORD", None)
            smtp_from = empresa.smtp_from if (empresa and empresa.smtp_from) else getattr(settings, "SMTP_FROM", "alertas@sitem.com")

            if not smtp_user or not smtp_password or not smtp_host:
                logger.info(f"[EMAIL MOCK] Enviando alerta por correo a {user.email} -> {mensaje}")
            else:
                try:
                    body = f"""
                    SMI - Sistema de Monitorización de Infraestructura
                    
                    Se ha generado una alerta en uno de tus servidores:
                    
                    Servidor: {servidor.nombre}
                    IP: {servidor.ip_direccion}
                    Alerta: {mensaje}
                    Fecha: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}
                    
                    Por favor, accede al panel de control para más detalles.
                    """

                    # Brevo expone una API HTTP alternativa a SMTP, útil cuando el hosting
                    # bloquea los puertos SMTP salientes (ej. Render Free Tier)
                    if "brevo" in smtp_host.lower():
                        headers = {
                            "api-key": smtp_password,
                            "Content-Type": "application/json",
                            "accept": "application/json"
                        }
                        payload = {
                            "sender": {
                                "email": smtp_from,
                                "name": "SMI Monitor"
                            },
                            "to": [
                                {
                                    "email": user.email
                                }
                            ],
                            "subject": f" ALERTA SMI: {servidor.nombre}",
                            "textContent": body
                        }
                        res = requests.post("https://api.brevo.com/v3/smtp/email", json=payload, headers=headers, timeout=10)
                        if res.status_code == 201:
                            logger.info(f"Correo de alerta enviado exitosamente a {user.email} (vía Brevo API)")
                        else:
                            logger.error(f"Error al enviar correo por API de Brevo: {res.status_code} - {res.text}")
                    else:
                        msg = MIMEMultipart()
                        msg['From'] = smtp_from
                        msg['To'] = user.email
                        msg['Subject'] = f" ALERTA SMI: {servidor.nombre}"
                        msg.attach(MIMEText(body, 'plain'))
                        
                        # Puerto 465 usa SSL directo; 587 usa STARTTLS (negociación sobre texto plano)
                        if smtp_port == 465:
                            with smtplib.SMTP_SSL(smtp_host, smtp_port) as server:
                                server.login(smtp_user, smtp_password)
                                server.send_message(msg)
                        else:
                            with smtplib.SMTP(smtp_host, smtp_port) as server:
                                server.starttls()
                                server.login(smtp_user, smtp_password)
                                server.send_message(msg)
                        logger.info(f"Correo de alerta enviado exitosamente a {user.email}")
                except Exception as e:
                    logger.error(f"Error al enviar correo electrónico a {user.email}: {e}")
