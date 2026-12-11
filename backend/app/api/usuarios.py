import hmac
import logging
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from jwt.exceptions import InvalidTokenError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, ip_cliente, require_admin
from app.core.cifrado import cifrar
from app.core.config import settings
from app.core.limitador import limitador
from app.core.security import (
    TIPO_RESET,
    crear_token_reset,
    crear_token_sesion,
    decodificar_token,
    get_password_hash,
    huella_password,
    verify_password,
)
from app.crud import usuario as crud_usuario
from app.db.database import get_db
from app.models.enums import RolUsuario
from app.models.models import Empresa, Usuario
from app.schemas.usuario import (
    AjustesUpdate,
    CambioPassword,
    EmpresaSMTPResponse,
    EmpresaSMTPUpdate,
    PasswordNueva,
    RegistroEmpresaCreate,
    RestablecerPassword,
    SolicitudRecuperacion,
    Token,
    UsuarioCreate,
    UsuarioResponse,
    UsuarioResumen,
)
from app.services import auditoria
from app.services.auditoria import de_empresa, de_usuario
from app.services.notificador import enviar_email

router = APIRouter()
logger = logging.getLogger("uvicorn.error")


def verificar_clave_maestra(x_master_key: str) -> None:
    """Compara la clave maestra en tiempo constante (evita ataques de temporización)."""
    if not hmac.compare_digest(x_master_key.encode(), settings.MASTER_SECRET_KEY.encode()):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acceso denegado: Clave maestra de plataforma inválida."
        )


def _ip_cliente(request: Request) -> str:
    return ip_cliente(request) or "desconocida"


def _comprobar_limite(clave: str, maximo: int) -> None:
    """Responde 429 si la clave ha agotado sus intentos dentro de la ventana."""
    espera = limitador.segundos_bloqueo(clave, maximo, settings.LOGIN_VENTANA_MINUTOS * 60)
    if espera:
        minutos = max(1, round(espera / 60))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Demasiados intentos. Vuelve a intentarlo dentro de {minutos} min.",
            headers={"Retry-After": str(espera)},
        )


# -------------------------------------------------------------------
# REGISTRO MAESTRO (SOLO SUPERADMIN PLATAFORMA)
# -------------------------------------------------------------------
@router.post("/crear-empresa-master", status_code=status.HTTP_201_CREATED)
def crear_empresa_por_superadmin(
    datos: RegistroEmpresaCreate,
    x_master_key: str = Header(...),
    db: Session = Depends(get_db)
):
    """
    Endpoint exclusivo para el Superadmin de la plataforma.
    Permite dar de alta una nueva empresa y a su Administrador raíz
    mediante una clave maestra de infraestructura enviada por header HTTP.
    """
    verificar_clave_maestra(x_master_key)

    if crud_usuario.get_usuario_by_email(db, email=datos.email):
        raise HTTPException(status_code=400, detail="El email del administrador ya está registrado.")

    empresa_existente = db.query(Empresa).filter(Empresa.nombre == datos.nombre_empresa).first()
    if empresa_existente:
        raise HTTPException(status_code=400, detail="El nombre de la empresa ya está en uso.")

    nueva_empresa = Empresa(nombre=datos.nombre_empresa)
    db.add(nueva_empresa)
    # flush() para obtener el ID generado sin cerrar la transacción,
    # ya que el usuario necesita empresa_id antes del commit conjunto
    db.flush()

    nuevo_admin = Usuario(
        email=datos.email,
        password_hash=get_password_hash(datos.password),
        rol=RolUsuario.ADMIN.value,
        empresa_id=nueva_empresa.id
    )
    db.add(nuevo_admin)
    auditoria.registrar(db, "empresa.crear", empresa_id=nueva_empresa.id, email="Plataforma (clave maestra)",
                        objetivo=de_empresa(nueva_empresa), detalle=f"Alta de la empresa con el administrador {datos.email}")
    db.commit()

    return {
        "mensaje": f"Empresa '{nueva_empresa.nombre}' creada con éxito.",
        "admin_email": nuevo_admin.email,
        "empresa_id": nueva_empresa.id
    }


# -------------------------------------------------------------------
# CREACIÓN DE EMPLEADOS (SOLO ADMINS)
# -------------------------------------------------------------------
@router.post("/empleados", status_code=status.HTTP_201_CREATED)
def crear_empleado(
    usuario: UsuarioCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_admin),
    ip: Optional[str] = Depends(ip_cliente),
):
    """
    Permite a un Administrador crear cuentas para miembros de su equipo.
    El nuevo usuario hereda automáticamente la empresa_id del administrador
    que lo crea, garantizando el aislamiento multi-tenant.
    """
    if crud_usuario.get_usuario_by_email(db, email=usuario.email):
        raise HTTPException(status_code=400, detail="Este email ya está registrado.")

    nuevo_usuario = Usuario(
        email=usuario.email,
        password_hash=get_password_hash(usuario.password),
        rol=usuario.rol.value,
        empresa_id=current_user.empresa_id
    )

    db.add(nuevo_usuario)
    db.flush()  # para tener su id en el registro de auditoría
    rol = "administrador" if nuevo_usuario.rol == RolUsuario.ADMIN.value else "técnico"
    auditoria.registrar(db, "usuario.crear", usuario=current_user, objetivo=de_usuario(nuevo_usuario), ip=ip,
                        detalle=f"Alta de {nuevo_usuario.email} como {rol}")
    db.commit()

    return {"mensaje": f"Usuario {usuario.email} añadido a tu equipo."}


# -------------------------------------------------------------------
# LOGIN Y PERFIL
# -------------------------------------------------------------------
@router.post("/login", response_model=Token)
def login_for_access_token(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):
    """
    Autentica credenciales y devuelve un JWT con expiración configurable.
    Tras demasiados intentos fallidos (por email o por IP) responde 429 durante un tiempo.
    """
    clave_email = f"login-email:{form_data.username.strip().lower()}"
    clave_ip = f"login-ip:{_ip_cliente(request)}"
    _comprobar_limite(clave_email, settings.LOGIN_MAX_INTENTOS)
    _comprobar_limite(clave_ip, settings.LOGIN_MAX_INTENTOS_IP)

    usuario = crud_usuario.authenticate_usuario(
        db, email=form_data.username, password=form_data.password
    )

    if not usuario:
        limitador.registrar_fallo(clave_email)
        limitador.registrar_fallo(clave_ip)
        # Solo consta si la cuenta existe (en su empresa); los intentos bloqueados (429) no se
        # registran, así un ataque no puede llenar la tabla
        cuenta = crud_usuario.get_usuario_by_email(db, email=form_data.username)
        if cuenta:
            auditoria.registrar(db, "sesion.fallido", usuario=cuenta, ip=_ip_cliente(request), detalle="Contraseña incorrecta")
            db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Correo electrónico o contraseña incorrectos",
            headers={"WWW-Authenticate": "Bearer"},
        )

    limitador.reiniciar(clave_email)
    auditoria.registrar(db, "sesion.inicio", usuario=usuario, ip=_ip_cliente(request), detalle="Inició sesión en el panel")
    db.commit()
    return {"access_token": crear_token_sesion(usuario.email, usuario.password_hash), "token_type": "bearer"}


@router.get("/me", response_model=UsuarioResponse)
def read_users_me(current_user: Usuario = Depends(get_current_user)):
    """Devuelve los datos del usuario actualmente autenticado."""
    return current_user


@router.put("/me/password", response_model=Token)
def cambiar_mi_password(
    datos: CambioPassword,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    ip: Optional[str] = Depends(ip_cliente),
):
    """
    Cambia la contraseña del usuario autenticado. Cierra sus demás sesiones (los tokens
    anteriores dejan de valer) y devuelve un token nuevo para seguir conectado.
    """
    if not verify_password(datos.password_actual, current_user.password_hash):
        raise HTTPException(status_code=400, detail="La contraseña actual no es correcta.")
    if datos.password_actual == datos.password_nueva:
        raise HTTPException(status_code=400, detail="La nueva contraseña debe ser distinta de la actual.")

    current_user.password_hash = get_password_hash(datos.password_nueva)
    auditoria.registrar(db, "cuenta.password", usuario=current_user, ip=ip,
                        detalle="Cambió su contraseña; sus demás sesiones se cerraron")
    db.commit()
    return {"access_token": crear_token_sesion(current_user.email, current_user.password_hash), "token_type": "bearer"}


@router.post("/recuperar-password", status_code=status.HTTP_202_ACCEPTED)
def solicitar_recuperacion_password(
    datos: SolicitudRecuperacion,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Envía por correo un enlace para restablecer la contraseña (válido 30 minutos y de un
    solo uso). Responde siempre lo mismo, exista o no el email, para no revelar qué
    cuentas hay registradas. El envío se hace en segundo plano por la misma razón.
    """
    clave_ip = f"recuperar-ip:{_ip_cliente(request)}"
    _comprobar_limite(clave_ip, settings.LOGIN_MAX_INTENTOS)
    limitador.registrar_fallo(clave_ip)  # cuenta cada solicitud, no solo las fallidas

    usuario = crud_usuario.get_usuario_by_email(db, email=datos.email)
    if usuario:
        token = crear_token_reset(usuario.email, usuario.password_hash)
        enlace = f"{settings.FRONTEND_URL.rstrip('/')}/restablecer?token={token}"
        cuerpo = (
            "Hemos recibido una solicitud para restablecer la contraseña de tu cuenta de SMI.\n\n"
            f"Para elegir una contraseña nueva abre este enlace (caduca en {settings.RESET_TOKEN_EXPIRE_MINUTES} minutos):\n"
            f"{enlace}\n\n"
            "Si no lo has solicitado tú, ignora este correo: tu contraseña no cambiará.\n"
        )
        background_tasks.add_task(enviar_email, usuario.empresa, usuario.email, "SMI: restablecer contraseña", cuerpo)
        auditoria.registrar(db, "cuenta.recuperar", usuario=usuario, ip=_ip_cliente(request),
                            detalle="Se envió un enlace para restablecer la contraseña")
        db.commit()

    return {"mensaje": "Si el correo está registrado, recibirás un enlace para restablecer la contraseña."}


@router.post("/restablecer-password")
def restablecer_password(
    datos: RestablecerPassword,
    db: Session = Depends(get_db),
    ip: Optional[str] = Depends(ip_cliente),
):
    """Fija una contraseña nueva a partir del enlace recibido por correo."""
    error = HTTPException(status_code=400, detail="El enlace no es válido o ha caducado. Solicita uno nuevo.")
    try:
        payload = decodificar_token(datos.token, TIPO_RESET)
    except InvalidTokenError:
        raise error

    usuario = crud_usuario.get_usuario_by_email(db, email=payload["sub"])
    # La huella deja de coincidir en cuanto la contraseña cambia: el enlace es de un solo uso
    if not usuario or not hmac.compare_digest(payload["pv"], huella_password(usuario.password_hash)):
        raise error

    usuario.password_hash = get_password_hash(datos.password_nueva)
    auditoria.registrar(db, "cuenta.restablecer", usuario=usuario, ip=ip,
                        detalle="Restableció su contraseña con el enlace del correo")
    db.commit()
    limitador.reiniciar(f"login-email:{usuario.email.lower()}")
    return {"mensaje": "Contraseña restablecida. Ya puedes iniciar sesión."}


@router.get("/empleados", response_model=List[UsuarioResumen])
def listar_empleados(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_admin)
):
    """Devuelve todos los usuarios que pertenecen a la misma empresa que el administrador."""
    return (
        db.query(Usuario)
        .filter(Usuario.empresa_id == current_user.empresa_id)
        .order_by(Usuario.email)
        .all()
    )


@router.put("/empleados/{usuario_id}/password")
def restablecer_password_empleado(
    usuario_id: UUID,
    datos: PasswordNueva,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_admin),
    ip: Optional[str] = Depends(ip_cliente),
):
    """Un administrador asigna una contraseña temporal a un miembro de su equipo."""
    if current_user.id == usuario_id:
        raise HTTPException(status_code=400, detail="Para cambiar tu propia contraseña usa Ajustes.")

    empleado = db.query(Usuario).filter(
        Usuario.id == usuario_id, Usuario.empresa_id == current_user.empresa_id
    ).first()
    if not empleado:
        raise HTTPException(status_code=404, detail="Usuario no encontrado o no pertenece a tu equipo.")

    empleado.password_hash = get_password_hash(datos.password_nueva)
    auditoria.registrar(db, "usuario.password", usuario=current_user, objetivo=de_usuario(empleado), ip=ip,
                        detalle=f"Asignó una contraseña temporal a {empleado.email}; sus sesiones se cerraron")
    db.commit()
    return {"mensaje": f"Contraseña de {empleado.email} restablecida. Sus sesiones abiertas se han cerrado."}


@router.put("/ajustes")
def actualizar_ajustes(
    ajustes: AjustesUpdate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    ip: Optional[str] = Depends(ip_cliente),
):
    """Actualiza las preferencias y webhooks de notificación del usuario autenticado."""
    campos = ("discord_webhook", "slack_webhook", "recibir_alertas_email")
    antes = auditoria.instantanea(current_user, campos)
    current_user.discord_webhook = ajustes.discord_webhook
    current_user.slack_webhook = ajustes.slack_webhook
    if ajustes.recibir_alertas_email is not None:
        current_user.recibir_alertas_email = ajustes.recibir_alertas_email

    cambios = auditoria.cambios(antes, auditoria.instantanea(current_user, campos),
                                secretos=("discord_webhook", "slack_webhook"))
    if cambios:
        auditoria.registrar(db, "cuenta.avisos", usuario=current_user, objetivo=de_usuario(current_user), ip=ip,
                            cambios=cambios, detalle="Cambió sus canales de aviso")
    db.commit()
    db.refresh(current_user)

    return {"mensaje": "Ajustes actualizados correctamente"}


@router.get("/empresa/smtp", response_model=EmpresaSMTPResponse)
def obtener_smtp_empresa(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_admin)
):
    """Recupera los ajustes SMTP de la empresa del administrador (nunca la contraseña)."""
    empresa = current_user.empresa
    if not empresa:
        raise HTTPException(status_code=404, detail="Empresa no encontrada")

    return EmpresaSMTPResponse(
        smtp_host=empresa.smtp_host,
        smtp_port=empresa.smtp_port,
        smtp_user=empresa.smtp_user,
        smtp_from=empresa.smtp_from,
        has_password=bool(empresa.smtp_password)
    )


@router.put("/empresa/smtp")
def actualizar_smtp_empresa(
    smtp_data: EmpresaSMTPUpdate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_admin),
    ip: Optional[str] = Depends(ip_cliente),
):
    """
    Actualiza los ajustes SMTP de la empresa del administrador. La contraseña se guarda
    cifrada. Dejar el servidor vacío borra la configuración y se vuelve a usar la global.
    """
    empresa = current_user.empresa
    if not empresa:
        raise HTTPException(status_code=404, detail="Empresa no encontrada")

    campos = ("smtp_host", "smtp_port", "smtp_user", "smtp_from", "smtp_password")
    antes = auditoria.instantanea(empresa, campos)

    def registrar_cambios(detalle: str) -> None:
        cambios = auditoria.cambios(antes, auditoria.instantanea(empresa, campos), secretos=("smtp_password",))
        if cambios:
            auditoria.registrar(db, "empresa.smtp", usuario=current_user, objetivo=de_empresa(empresa), ip=ip,
                                cambios=cambios, detalle=detalle)

    if smtp_data.smtp_host is None:
        empresa.smtp_host = empresa.smtp_port = empresa.smtp_user = empresa.smtp_from = None
        empresa.smtp_password = None
        registrar_cambios("Quitó la configuración de correo propia: se usa la global")
        db.commit()
        return {"mensaje": "Configuración SMTP eliminada: se usará la configuración global del sistema."}

    empresa.smtp_host = smtp_data.smtp_host
    empresa.smtp_port = smtp_data.smtp_port
    empresa.smtp_user = smtp_data.smtp_user
    empresa.smtp_from = smtp_data.smtp_from

    # Solo sobrescribimos la contraseña si el frontend envía una nueva;
    # un campo vacío significa "mantener la existente"
    if smtp_data.smtp_password and smtp_data.smtp_password.strip():
        empresa.smtp_password = cifrar(smtp_data.smtp_password.strip())

    registrar_cambios("Cambió la configuración de correo de la empresa")
    db.commit()
    return {"mensaje": "Configuración SMTP de la empresa actualizada correctamente"}


@router.post("/empresa/smtp/prueba")
def probar_smtp_empresa(current_user: Usuario = Depends(require_admin)):
    """Envía un correo de prueba al administrador con la configuración SMTP vigente."""
    enviado = enviar_email(
        current_user.empresa,
        current_user.email,
        "SMI: correo de prueba",
        "Si lees esto, la configuración de correo de tu empresa en SMI funciona correctamente.\n",
    )
    if not enviado:
        raise HTTPException(
            status_code=400,
            detail="No se pudo enviar el correo. Revisa los datos del servidor SMTP (el detalle está en el log del backend).",
        )
    return {"mensaje": f"Correo de prueba enviado a {current_user.email}."}


# -------------------------------------------------------------------
# BORRAR EMPRESA (SOLO SUPERADMIN PLATAFORMA)
# -------------------------------------------------------------------
@router.delete("/empresa-master/{empresa_id}", status_code=status.HTTP_200_OK)
def eliminar_empresa_por_superadmin(
    empresa_id: UUID,  # tipado como UUID: un id mal formado devuelve 422 en vez de un error de BD
    x_master_key: str = Header(...),
    db: Session = Depends(get_db)
):
    """
    Endpoint exclusivo para el Superadmin.
    Elimina una empresa y, en cascada, todos sus usuarios, servidores y métricas.
    """
    verificar_clave_maestra(x_master_key)

    empresa = db.query(Empresa).filter(Empresa.id == empresa_id).first()
    if not empresa:
        raise HTTPException(status_code=404, detail="Empresa no encontrada.")

    nombre = empresa.nombre
    db.delete(empresa)
    db.commit()
    return {"mensaje": f"Empresa '{nombre}' y toda su infraestructura asociada han sido eliminadas."}


# -------------------------------------------------------------------
# ELIMINAR EMPLEADO (SOLO ADMIN DE LA EMPRESA)
# -------------------------------------------------------------------
@router.delete("/empleados/{usuario_id}", status_code=status.HTTP_200_OK)
def eliminar_empleado(
    usuario_id: UUID,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_admin),
    ip: Optional[str] = Depends(ip_cliente),
):
    """Permite a un Administrador eliminar a un miembro de su equipo."""

    if current_user.id == usuario_id:
        raise HTTPException(status_code=400, detail="No puedes eliminar tu propia cuenta de administrador.")

    # Filtro doble: el usuario debe existir Y pertenecer a la misma empresa que el admin
    empleado = db.query(Usuario).filter(Usuario.id == usuario_id, Usuario.empresa_id == current_user.empresa_id).first()
    if not empleado:
        raise HTTPException(status_code=404, detail="Usuario no encontrado o no pertenece a tu equipo.")

    rol = "administrador" if empleado.rol == RolUsuario.ADMIN.value else "técnico"
    auditoria.registrar(db, "usuario.eliminar", usuario=current_user, objetivo=de_usuario(empleado), ip=ip,
                        detalle=f"Borró la cuenta de {empleado.email} ({rol})")
    db.delete(empleado)
    db.commit()
    return {"mensaje": "Empleado eliminado correctamente del sistema."}
