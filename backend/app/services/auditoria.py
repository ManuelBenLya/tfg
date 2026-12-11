"""
Registro de auditoría (tabla registros_auditoria): quién hizo qué, cuándo y desde qué IP.

Los endpoints que cambian algo llaman a registrar(). Si el cambio se confirma en el propio
endpoint, el registro va en la misma transacción; si lo confirma una función del CRUD, se
registra justo después de que haya ido bien. En los cambios de configuración se guarda el
valor de antes y el de después de cada campo (cambios()). Nunca se guardan secretos: las
contraseñas, los tokens y los webhooks solo constan como «(oculto)».
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Iterable, Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.tiempo import ahora_utc
from app.models.models import Alerta, Empresa, RegistroAuditoria, Servidor, Usuario

CATEGORIAS = ("configuracion", "alertas", "accesos", "informes")

# Código de cada acción: (categoría, descripción)
ACCIONES = {
    "empresa.crear": ("configuracion", "Alta de la empresa"),
    "empresa.smtp": ("configuracion", "Correo de la empresa (SMTP)"),
    "servidor.crear": ("configuracion", "Alta de servidor"),
    "servidor.renombrar": ("configuracion", "Servidor renombrado"),
    "servidor.eliminar": ("configuracion", "Borrado de servidor"),
    "servidor.token": ("configuracion", "Nuevo token del agente"),
    "servidor.reglas": ("configuracion", "Reglas de alerta"),
    "servidor.silencio": ("configuracion", "Silencio de notificaciones"),
    "servidor.tecnicos": ("configuracion", "Técnicos asignados"),
    "servicios.vigilados": ("configuracion", "Servicios vigilados"),
    "comprobacion.crear": ("configuracion", "Alta de comprobación HTTP"),
    "comprobacion.editar": ("configuracion", "Cambio de comprobación HTTP"),
    "comprobacion.borrar": ("configuracion", "Borrado de comprobación HTTP"),
    "servicio.accion": ("configuracion", "Acción sobre un servicio"),
    "usuario.crear": ("configuracion", "Alta de usuario"),
    "usuario.eliminar": ("configuracion", "Borrado de usuario"),
    "cuenta.avisos": ("configuracion", "Canales de aviso"),
    "alerta.reconocer": ("alertas", "Alerta reconocida"),
    "alerta.resolver": ("alertas", "Alerta resuelta a mano"),
    "sesion.inicio": ("accesos", "Inicio de sesión"),
    "sesion.fallido": ("accesos", "Inicio de sesión fallido"),
    "cuenta.password": ("accesos", "Cambio de contraseña"),
    "cuenta.recuperar": ("accesos", "Recuperación de contraseña"),
    "cuenta.restablecer": ("accesos", "Contraseña restablecida"),
    "usuario.password": ("accesos", "Contraseña temporal asignada"),
    "informe.servidor": ("informes", "Informe PDF de servidor"),
    "informe.general": ("informes", "Informe PDF general"),
    "auditoria.exportar": ("informes", "Exportación a CSV"),
}

# Nombre de cada campo en el antes y el después
ETIQUETA_CAMPO = {
    "nombre": "Nombre",
    "ip_direccion": "IP",
    "aviso_cpu": "CPU · aviso (%)", "umbral_cpu": "CPU · crítico (%)",
    "aviso_ram": "RAM · aviso (%)", "umbral_ram": "RAM · crítico (%)",
    "aviso_disco": "Disco · aviso (%)", "umbral_disco": "Disco · crítico (%)",
    "aviso_red": "Latencia · aviso (ms)", "umbral_red": "Latencia · crítico (ms)",
    "alerta_duracion_min": "Minutos para alertar",
    "alerta_desconexion": "Avisar si el agente deja de enviar datos",
    "anomalias_activas": "Avisar de valores inusuales para la hora",
    "sensibilidad": "Sensibilidad",
    "silenciado_hasta": "Silenciado hasta",
    "smtp_host": "Servidor SMTP", "smtp_port": "Puerto SMTP", "smtp_user": "Usuario SMTP",
    "smtp_from": "Remitente", "smtp_password": "Contraseña SMTP",
    "discord_webhook": "Webhook de Discord", "slack_webhook": "Webhook de Slack",
    "recibir_alertas_email": "Recibir alertas por correo",
    "url": "URL", "codigo_esperado": "Código esperado", "latencia_max_ms": "Latencia máxima (ms)",
}
CAMPOS_REGLAS = (
    "aviso_cpu", "umbral_cpu", "aviso_ram", "umbral_ram", "aviso_disco", "umbral_disco", "aviso_red", "umbral_red",
    "alerta_duracion_min", "alerta_desconexion", "anomalias_activas", "sensibilidad",
)
OCULTO = "(oculto)"


@dataclass
class Objetivo:
    """Sobre qué se hizo la acción: un servidor, un usuario o la empresa."""
    tipo: str
    id: str
    nombre: str


def de_servidor(servidor: Servidor) -> Objetivo:
    return Objetivo("servidor", str(servidor.id), servidor.nombre)


def de_usuario(usuario: Usuario) -> Objetivo:
    return Objetivo("usuario", str(usuario.id), usuario.email)


def de_empresa(empresa: Empresa) -> Objetivo:
    return Objetivo("empresa", str(empresa.id), empresa.nombre)


def describir_alerta(alerta: Alerta) -> str:
    return f"«{alerta.mensaje}» (alerta n.º {alerta.id})"


def instantanea(objeto, campos: Iterable[str]) -> dict:
    """Valores actuales de unos campos, para compararlos después del cambio."""
    return {campo: getattr(objeto, campo) for campo in campos}


def _json(valor):
    if isinstance(valor, datetime):
        return valor.isoformat()
    if isinstance(valor, UUID):
        return str(valor)
    return valor


def cambios(antes: dict, despues: dict, secretos: Iterable[str] = ()) -> list[dict]:
    """
    Los campos que han cambiado, con su valor de antes y el de después. Los secretos solo
    dicen si había valor y si lo hay ahora.
    """
    secretos = set(secretos)
    resultado = []
    for campo, anterior in antes.items():
        nuevo = despues.get(campo)
        if anterior == nuevo:
            continue
        if campo in secretos:
            anterior, nuevo = (OCULTO if anterior else None), (OCULTO if nuevo else None)
        resultado.append({"campo": ETIQUETA_CAMPO.get(campo, campo), "antes": _json(anterior), "despues": _json(nuevo)})
    return resultado


def registrar(
    db: Session,
    accion: str,
    *,
    detalle: str,
    usuario: Optional[Usuario] = None,
    empresa_id=None,
    email: Optional[str] = None,
    objetivo: Optional[Objetivo] = None,
    cambios: Optional[list[dict]] = None,
    ip: Optional[str] = None,
) -> RegistroAuditoria:
    """Añade un registro a la sesión (lo confirma el commit de quien llama)."""
    categoria, _ = ACCIONES[accion]
    registro = RegistroAuditoria(
        empresa_id=empresa_id or usuario.empresa_id,
        momento=ahora_utc(),
        usuario_id=usuario.id if usuario else None,
        usuario_email=email or (usuario.email if usuario else None),
        categoria=categoria,
        accion=accion,
        objetivo_tipo=objetivo.tipo if objetivo else None,
        objetivo_id=objetivo.id if objetivo else None,
        objetivo_nombre=objetivo.nombre[:255] if objetivo else None,
        detalle=detalle[:500],
        cambios=cambios or None,
        ip=ip[:45] if ip else None,
    )
    db.add(registro)
    return registro


def respuesta(registro: RegistroAuditoria) -> dict:
    return {
        "id": registro.id,
        "momento": registro.momento,
        "usuario_email": registro.usuario_email,
        "categoria": registro.categoria,
        "accion": registro.accion,
        "accion_texto": ACCIONES.get(registro.accion, (None, registro.accion))[1],
        "objetivo_tipo": registro.objetivo_tipo,
        "objetivo_id": registro.objetivo_id,
        "objetivo_nombre": registro.objetivo_nombre,
        "detalle": registro.detalle,
        "cambios": registro.cambios,
        "ip": registro.ip,
    }
