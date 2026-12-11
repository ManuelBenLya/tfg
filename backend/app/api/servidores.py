from datetime import timedelta
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, ip_cliente, nombre_fichero, require_admin
from app.core.tiempo import ahora_utc
from app.crud import accion as crud_accion
from app.crud import alerta as crud_alerta
from app.crud import comprobacion as crud_comprobacion
from app.crud import servicio as crud_servicio
from app.crud import servidor as crud_servidor
from app.db.database import get_db
from app.models.models import Empresa, Servidor, Usuario
from app.schemas.servidor import (
    AsignarUsuariosRequest,
    LineaBaseResponse,
    MensajeResponse,
    ReglasAlertaUpdate,
    ServidorCreadoResponse,
    ServidorCreate,
    ServidorResponse,
    ServidorUpdate,
    SilenciarRequest,
    SilencioResponse,
    TokenRegeneradoResponse,
    UmbralesUpdate,
)
from app.schemas.servicio import (
    AccionCrear, AccionResponse, ComprobacionCrear, ComprobacionResponse, ServiciosServidorResponse, VigiladosUpdate,
)
from app.services import auditoria, informe, lineas_base
from app.services.auditoria import de_servidor
from app.services.pdf_generator import crear_informe_general, crear_informe_servidor


router = APIRouter(tags=["Servidores"])


# -------------------------------------------------------------------
# DEPENDENCIAS REUSABLES
# -------------------------------------------------------------------
def get_servidor_admin(
    servidor_id: UUID,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_admin)
) -> Servidor:
    """Obtiene un servidor verificando que pertenece a la empresa del administrador."""
    servidor = db.query(Servidor).filter(
        Servidor.id == servidor_id,
        Servidor.empresa_id == current_user.empresa_id
    ).first()
    if not servidor:
        raise HTTPException(status_code=404, detail="Servidor no encontrado.")
    return servidor

def get_servidor_permitido(
    servidor_id: UUID,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user)
) -> Servidor:
    """
    Obtiene un servidor que el usuario puede ver: cualquiera de su empresa si es
    administrador, o uno de sus servidores asignados si es técnico.
    """
    servidor = (
        crud_servidor.query_servidores_visibles(db, current_user)
        .filter(Servidor.id == servidor_id)
        .first()
    )
    if not servidor:
        raise HTTPException(status_code=404, detail="Servidor no encontrado o sin acceso.")
    return servidor


@router.post("/", response_model=ServidorCreadoResponse, status_code=status.HTTP_201_CREATED)
def crear_servidor(
    servidor: ServidorCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_admin),
    ip: Optional[str] = Depends(ip_cliente),
):
    """Registra un nuevo servidor y devuelve el token de autenticación en texto plano (solo esta vez)."""
    nuevo_servidor, token_plano = crud_servidor.create_servidor(
        db=db,
        servidor=servidor,
        empresa_id=current_user.empresa_id,
        admin=current_user
    )
    auditoria.registrar(db, "servidor.crear", usuario=current_user, objetivo=de_servidor(nuevo_servidor), ip=ip,
                        detalle=f"Alta del servidor {nuevo_servidor.nombre} ({nuevo_servidor.ip_direccion})")
    db.commit()

    # El token en claro solo existe en esta respuesta; el objeto ORM conserva el hash
    datos = ServidorResponse.model_validate(nuevo_servidor).model_dump()
    return ServidorCreadoResponse(**datos, token_auth=token_plano)


@router.get("/", response_model=List[ServidorResponse])
def listar_servidores(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user)
):
    """
    Devuelve los servidores visibles para el usuario (todos los de la empresa si es
    administrador) con su estado Online/Offline calculado a partir de la última métrica.
    """
    servidores = (
        crud_servidor.query_servidores_visibles(db, current_user)
        .order_by(Servidor.nombre)
        .all()
    )
    return crud_servidor.calcular_estados(db, servidores)


@router.post("/{servidor_id}/regenerar-token", response_model=TokenRegeneradoResponse)
def regenerar_token_servidor(
    db: Session = Depends(get_db),
    servidor: Servidor = Depends(get_servidor_admin),
    current_user: Usuario = Depends(require_admin),
    ip: Optional[str] = Depends(ip_cliente),
):
    """
    Genera un token nuevo para el agente del servidor e invalida el anterior.
    Útil si el token se ha filtrado o se ha perdido, sin tener que borrar el servidor
    (y con él todo su histórico).
    """
    token = crud_servidor.regenerar_token(db, servidor)
    auditoria.registrar(db, "servidor.token", usuario=current_user, objetivo=de_servidor(servidor), ip=ip,
                        detalle="Generó un token nuevo para el agente; el anterior dejó de valer")
    db.commit()
    return {"token_auth": token}


@router.patch("/{servidor_id}/umbrales", response_model=MensajeResponse)
def actualizar_umbrales(
    umbrales: UmbralesUpdate,
    db: Session = Depends(get_db),
    servidor: Servidor = Depends(get_servidor_admin),
    current_user: Usuario = Depends(require_admin),
    ip: Optional[str] = Depends(ip_cliente),
):
    """
    Forma anterior de /reglas-alerta: cambia solo los límites críticos (un límite de aviso
    mayor que el nuevo crítico se baja hasta él). Solo accesible por administradores.
    """
    antes = auditoria.instantanea(servidor, auditoria.CAMPOS_REGLAS)
    for metrica in ("cpu", "ram", "disco", "red"):
        critico = getattr(umbrales, f"umbral_{metrica}")
        setattr(servidor, f"umbral_{metrica}", critico)
        aviso = getattr(servidor, f"aviso_{metrica}")
        if aviso is not None and aviso > critico:
            setattr(servidor, f"aviso_{metrica}", critico)

    _registrar_reglas(db, servidor, current_user, ip, antes)
    db.commit()
    return {"mensaje": "Umbrales actualizados correctamente"}


def _registrar_reglas(db: Session, servidor: Servidor, usuario: Usuario, ip: Optional[str], antes: dict) -> None:
    cambios = auditoria.cambios(antes, auditoria.instantanea(servidor, auditoria.CAMPOS_REGLAS))
    if cambios:
        auditoria.registrar(db, "servidor.reglas", usuario=usuario, objetivo=de_servidor(servidor), ip=ip, cambios=cambios,
                            detalle=f"Cambió {len(cambios)} regla{'s' if len(cambios) != 1 else ''} de alerta")


@router.put("/{servidor_id}/reglas-alerta", response_model=MensajeResponse)
def actualizar_reglas_alerta(
    reglas: ReglasAlertaUpdate,
    db: Session = Depends(get_db),
    servidor: Servidor = Depends(get_servidor_admin),
    current_user: Usuario = Depends(require_admin),
    ip: Optional[str] = Depends(ip_cliente),
):
    """
    Límites de aviso y críticos de cada métrica, cuánto tiempo deben superarse para alertar,
    si se avisa cuando el agente deja de enviar datos y los umbrales dinámicos (anomalías y
    sensibilidad). Solo accesible por administradores.
    """
    estaban_activas = servidor.anomalias_activas
    antes = auditoria.instantanea(servidor, auditoria.CAMPOS_REGLAS)
    for campo, valor in reglas.model_dump(exclude_none=True).items():
        setattr(servidor, campo, valor)

    activas = crud_alerta.activas(db, servidor.id)
    for alerta in activas.values():
        sin_vigilar = (
            (alerta.clave == "conexion" and not servidor.alerta_desconexion)
            or (alerta.tipo == "anomalia" and not servidor.anomalias_activas)
        )
        if sin_vigilar:
            crud_alerta.resolver(alerta, texto=alerta.mensaje, resolucion="sin_vigilancia")
    _registrar_reglas(db, servidor, current_user, ip, antes)
    db.commit()
    if servidor.anomalias_activas and not estaban_activas:
        # Se activan: se calcula ya la línea base en lugar de esperar al recálculo horario
        lineas_base.recalcular(db, servidor)
    return {"mensaje": "Reglas de alerta actualizadas correctamente"}


@router.get("/{servidor_id}/linea-base", response_model=LineaBaseResponse)
def obtener_linea_base(
    db: Session = Depends(get_db),
    servidor: Servidor = Depends(get_servidor_permitido)
):
    """
    Umbrales dinámicos del servidor: lo normal en la franja horaria actual para CPU, RAM y
    latencia, y cuántas franjas están listas, aprendiendo, son irregulares o ya las cubre
    el límite de aviso fijo.
    """
    return lineas_base.resumen(db, servidor)


@router.post("/{servidor_id}/silenciar", response_model=SilencioResponse)
def silenciar_servidor(
    datos: SilenciarRequest,
    db: Session = Depends(get_db),
    servidor: Servidor = Depends(get_servidor_admin),
    current_user: Usuario = Depends(require_admin),
    ip: Optional[str] = Depends(ip_cliente),
):
    """
    Mantenimiento: durante los minutos indicados las alertas del servidor se siguen
    registrando, pero no se notifican. Con 0 se quita el silencio.
    """
    if datos.minutos == 0:
        servidor.silenciado_hasta = None
        mensaje = "Las alertas del servidor vuelven a notificarse"
    else:
        ahora = ahora_utc()
        servidor.silenciado_hasta = ahora + timedelta(minutes=datos.minutos)
        mensaje = f"Notificaciones silenciadas durante {crud_alerta.texto_duracion(ahora, servidor.silenciado_hasta)}"
    auditoria.registrar(db, "servidor.silencio", usuario=current_user, objetivo=de_servidor(servidor), ip=ip,
                        detalle=mensaje)
    db.commit()
    return {"mensaje": mensaje, "silenciado_hasta": servidor.silenciado_hasta}


@router.put("/{servidor_id}/asignar-usuarios", response_model=MensajeResponse)
def asignar_usuarios_a_servidor(
    request: AsignarUsuariosRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_admin),
    servidor: Servidor = Depends(get_servidor_admin),
    ip: Optional[str] = Depends(ip_cliente),
):
    """
    Define qué usuarios pueden supervisar un servidor concreto.
    Sobrescribe la lista completa; SQLAlchemy gestiona las operaciones
    DELETE/INSERT en la tabla intermedia usuario_servidor automáticamente.
    """
    usuarios_a_asignar = db.query(Usuario).filter(
        Usuario.id.in_(request.usuario_ids),
        Usuario.empresa_id == current_user.empresa_id
    ).all()

    antes = sorted(u.email for u in servidor.usuarios_con_acceso)
    servidor.usuarios_con_acceso = usuarios_a_asignar
    despues = sorted(u.email for u in usuarios_a_asignar)
    if antes != despues:
        auditoria.registrar(
            db, "servidor.tecnicos", usuario=current_user, objetivo=de_servidor(servidor), ip=ip,
            detalle=f"Cambió quién puede ver el servidor ({len(despues)} usuario{'s' if len(despues) != 1 else ''})",
            cambios=[{"campo": "Con acceso", "antes": ", ".join(antes) or None, "despues": ", ".join(despues) or None}],
        )
    db.commit()

    return {"mensaje": "Accesos actualizados correctamente"}


# -------------------------------------------------------------------
# INFORMES PDF
# -------------------------------------------------------------------
PERIODO_INFORME = Query("24h", pattern="^(24h|7d|30d)$", description="Periodo del informe: 24h, 7d o 30d")


def _respuesta_pdf(pdf, nombre: str) -> StreamingResponse:
    limpio = nombre_fichero(nombre, "informe")
    return StreamingResponse(pdf, media_type="application/pdf",
                             headers={"Content-Disposition": f'attachment; filename="{limpio}.pdf"'})


@router.get("/reporte-pdf")
def descargar_informe_general(
    periodo: str = PERIODO_INFORME,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    ip: Optional[str] = Depends(ip_cliente),
):
    """
    Informe PDF de la infraestructura: los servidores que el usuario puede ver (todos los de la
    empresa si es administrador; los asignados si es técnico), de peor a mejor.
    """
    servidores = crud_servidor.query_servidores_visibles(db, current_user).order_by(Servidor.nombre).all()
    if not servidores:
        raise HTTPException(status_code=404, detail="No hay servidores de los que hacer el informe.")
    auditoria.registrar(db, "informe.general", usuario=current_user, ip=ip,
                        detalle=f"Informe general ({informe.PERIODOS[periodo].nombre.lower()}, "
                                f"{len(servidores)} servidor{'es' if len(servidores) != 1 else ''})")
    db.commit()
    crud_servidor.calcular_estados(db, servidores)
    empresa = db.get(Empresa, current_user.empresa_id)
    nombre_empresa = empresa.nombre if empresa else "Infraestructura"
    resumen = informe.resumir_general(db, servidores, nombre_empresa, informe.PERIODOS[periodo])
    return _respuesta_pdf(crear_informe_general(resumen, current_user.email), f"Informe_general_{nombre_empresa}_{periodo}")


@router.get("/{servidor_id}/reporte-pdf")
def descargar_reporte_pdf(
    periodo: str = PERIODO_INFORME,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    servidor: Servidor = Depends(get_servidor_permitido),
    ip: Optional[str] = Depends(ip_cliente),
):
    """
    Informe PDF de un servidor en el periodo elegido: diagnóstico, recursos con gráficas,
    discos, alertas y servicios vigilados. Solo para usuarios que pueden ver el servidor.
    """
    auditoria.registrar(db, "informe.servidor", usuario=current_user, objetivo=de_servidor(servidor), ip=ip,
                        detalle=f"Informe del servidor ({informe.PERIODOS[periodo].nombre.lower()})")
    db.commit()
    crud_servidor.calcular_estados(db, [servidor])
    resumen = informe.resumir_servidor(db, servidor, informe.PERIODOS[periodo])
    return _respuesta_pdf(crear_informe_servidor(resumen, current_user.email), f"Informe_{servidor.nombre}_{periodo}")


# -------------------------------------------------------------------
# SERVICIOS DEL SISTEMA
# -------------------------------------------------------------------
@router.get("/{servidor_id}/servicios", response_model=ServiciosServidorResponse)
def obtener_servicios(servidor: Servidor = Depends(get_servidor_permitido)):
    """Último informe de servicios del agente (para elegir cuáles vigilar) y los vigilados."""
    return crud_servicio.servicios_de_servidor(servidor)


@router.put("/{servidor_id}/servicios-vigilados", response_model=ServiciosServidorResponse)
def actualizar_servicios_vigilados(
    datos: VigiladosUpdate,
    db: Session = Depends(get_db),
    servidor: Servidor = Depends(get_servidor_admin),
    current_user: Usuario = Depends(require_admin),
    ip: Optional[str] = Depends(ip_cliente),
):
    """Sustituye la lista de servicios vigilados del servidor (solo administradores)."""
    antes = {(v.origen, v.nombre) for v in servidor.servicios_vigilados if v.origen != "http"}
    respuesta = crud_servicio.actualizar_vigilados(db, servidor, datos.servicios)
    despues = {(v.origen, v.nombre) for v in servidor.servicios_vigilados if v.origen != "http"}
    nuevos, quitados = sorted(despues - antes), sorted(antes - despues)
    if nuevos or quitados:
        partes = []
        if nuevos:
            partes.append(f"empezó a vigilar {len(nuevos)}")
        if quitados:
            partes.append(f"dejó de vigilar {len(quitados)}")
        auditoria.registrar(
            db, "servicios.vigilados", usuario=current_user, objetivo=de_servidor(servidor), ip=ip,
            detalle=(" y ".join(partes) + f" servicio{'s' if len(nuevos) + len(quitados) != 1 else ''}").capitalize(),
            cambios=[{"campo": crud_servicio.etiqueta(o, n), "antes": "no vigilado", "despues": "vigilado"} for o, n in nuevos]
                    + [{"campo": crud_servicio.etiqueta(o, n), "antes": "vigilado", "despues": "no vigilado"} for o, n in quitados],
        )
        db.commit()
    return respuesta


# -------------------------------------------------------------------
# COMPROBACIONES HTTP
# -------------------------------------------------------------------
@router.get("/{servidor_id}/comprobaciones", response_model=list[ComprobacionResponse])
def listar_comprobaciones(servidor: Servidor = Depends(get_servidor_permitido)):
    return servidor.comprobaciones_http


@router.post("/{servidor_id}/comprobaciones", response_model=ComprobacionResponse, status_code=status.HTTP_201_CREATED)
def crear_comprobacion(
    datos: ComprobacionCrear,
    db: Session = Depends(get_db),
    servidor: Servidor = Depends(get_servidor_admin),
    current_user: Usuario = Depends(require_admin),
    ip: Optional[str] = Depends(ip_cliente),
):
    """Crea una comprobación HTTP; queda vigilada y el agente la ejecuta desde el próximo minuto."""
    comprobacion = crud_comprobacion.crear(db, servidor, datos)
    auditoria.registrar(db, "comprobacion.crear", usuario=current_user, objetivo=de_servidor(servidor), ip=ip,
                        detalle=f"Comprobación «{comprobacion.nombre}» de {comprobacion.url}")
    db.commit()
    return comprobacion


@router.put("/{servidor_id}/comprobaciones/{comprobacion_id}", response_model=ComprobacionResponse)
def actualizar_comprobacion(
    comprobacion_id: int,
    datos: ComprobacionCrear,
    db: Session = Depends(get_db),
    servidor: Servidor = Depends(get_servidor_admin),
    current_user: Usuario = Depends(require_admin),
    ip: Optional[str] = Depends(ip_cliente),
):
    campos = ("nombre", "url", "codigo_esperado", "latencia_max_ms")
    antes = auditoria.instantanea(crud_comprobacion.obtener(servidor, comprobacion_id), campos)
    comprobacion = crud_comprobacion.actualizar(db, servidor, comprobacion_id, datos)
    cambios = auditoria.cambios(antes, auditoria.instantanea(comprobacion, campos))
    if cambios:
        auditoria.registrar(db, "comprobacion.editar", usuario=current_user, objetivo=de_servidor(servidor), ip=ip,
                            cambios=cambios, detalle=f"Comprobación «{comprobacion.nombre}»")
        db.commit()
    return comprobacion


@router.delete("/{servidor_id}/comprobaciones/{comprobacion_id}", status_code=status.HTTP_204_NO_CONTENT)
def borrar_comprobacion(
    comprobacion_id: int,
    db: Session = Depends(get_db),
    servidor: Servidor = Depends(get_servidor_admin),
    current_user: Usuario = Depends(require_admin),
    ip: Optional[str] = Depends(ip_cliente),
):
    comprobacion = crud_comprobacion.obtener(servidor, comprobacion_id)
    detalle = f"Comprobación «{comprobacion.nombre}» de {comprobacion.url}"
    crud_comprobacion.borrar(db, servidor, comprobacion_id)
    auditoria.registrar(db, "comprobacion.borrar", usuario=current_user, objetivo=de_servidor(servidor), ip=ip,
                        detalle=detalle)
    db.commit()


# -------------------------------------------------------------------
# EDITAR NOMBRE DEL SERVIDOR
# -------------------------------------------------------------------
@router.put("/{servidor_id}", response_model=MensajeResponse, status_code=status.HTTP_200_OK)
def actualizar_servidor(
    datos: ServidorUpdate,
    db: Session = Depends(get_db),
    servidor: Servidor = Depends(get_servidor_admin),
    current_user: Usuario = Depends(require_admin),
    ip: Optional[str] = Depends(ip_cliente),
):
    """Permite a un administrador actualizar el nombre de un servidor de su empresa."""
    anterior = servidor.nombre
    servidor.nombre = datos.nombre
    if anterior != servidor.nombre:
        auditoria.registrar(db, "servidor.renombrar", usuario=current_user, objetivo=de_servidor(servidor), ip=ip,
                            detalle=f"Antes se llamaba {anterior}",
                            cambios=auditoria.cambios({"nombre": anterior}, {"nombre": servidor.nombre}))
    db.commit()
    return {"mensaje": "Nombre del servidor actualizado correctamente."}


# -------------------------------------------------------------------
# ELIMINAR SERVIDOR (Y SUS MÉTRICAS)
# -------------------------------------------------------------------
@router.delete("/{servidor_id}", response_model=MensajeResponse, status_code=status.HTTP_200_OK)
def eliminar_servidor(
    db: Session = Depends(get_db),
    servidor: Servidor = Depends(get_servidor_admin),
    current_user: Usuario = Depends(require_admin),
    ip: Optional[str] = Depends(ip_cliente),
):
    """
    Elimina un servidor y toda su información asociada.
    Las métricas y alertas las borra la base de datos (ON DELETE CASCADE). Su registro de
    auditoría se conserva (no depende del servidor).
    """
    auditoria.registrar(db, "servidor.eliminar", usuario=current_user, objetivo=de_servidor(servidor), ip=ip,
                        detalle=f"Borró el servidor {servidor.nombre} ({servidor.ip_direccion}) con todo su histórico")
    db.delete(servidor)
    db.commit()
    return {"mensaje": "Servidor y todas sus métricas eliminados correctamente."}


# -------------------------------------------------------------------
# ACCIONES REMOTAS
# -------------------------------------------------------------------
@router.post("/{servidor_id}/acciones", response_model=AccionResponse, status_code=status.HTTP_201_CREATED)
def pedir_accion(
    datos: AccionCrear,
    db: Session = Depends(get_db),
    servidor: Servidor = Depends(get_servidor_admin),
    current_user: Usuario = Depends(require_admin),
    ip: Optional[str] = Depends(ip_cliente),
):
    """
    Pide reiniciar, parar o arrancar un servicio vigilado (solo administradores). El agente la
    recoge en su siguiente envío de métricas; el resultado se consulta en /api/servicios/acciones.
    """
    accion = crud_accion.crear(db, servidor, current_user, datos)
    auditoria.registrar(db, "servicio.accion", usuario=current_user, objetivo=de_servidor(servidor), ip=ip,
                        detalle=f"Pidió {accion.accion} {crud_servicio.etiqueta(accion.origen, accion.nombre)}")
    db.commit()
    return crud_accion.respuesta(accion)
