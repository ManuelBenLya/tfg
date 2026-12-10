import re
import unicodedata
from datetime import timedelta
from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin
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
from app.services import informe, lineas_base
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
    current_user: Usuario = Depends(require_admin)
):
    """Registra un nuevo servidor y devuelve el token de autenticación en texto plano (solo esta vez)."""
    nuevo_servidor, token_plano = crud_servidor.create_servidor(
        db=db,
        servidor=servidor,
        empresa_id=current_user.empresa_id,
        admin=current_user
    )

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
    servidor: Servidor = Depends(get_servidor_admin)
):
    """
    Genera un token nuevo para el agente del servidor e invalida el anterior.
    Útil si el token se ha filtrado o se ha perdido, sin tener que borrar el servidor
    (y con él todo su histórico).
    """
    return {"token_auth": crud_servidor.regenerar_token(db, servidor)}


@router.patch("/{servidor_id}/umbrales", response_model=MensajeResponse)
def actualizar_umbrales(
    umbrales: UmbralesUpdate,
    db: Session = Depends(get_db),
    servidor: Servidor = Depends(get_servidor_admin)
):
    """
    Forma anterior de /reglas-alerta: cambia solo los límites críticos (un límite de aviso
    mayor que el nuevo crítico se baja hasta él). Solo accesible por administradores.
    """
    for metrica in ("cpu", "ram", "disco", "red"):
        critico = getattr(umbrales, f"umbral_{metrica}")
        setattr(servidor, f"umbral_{metrica}", critico)
        aviso = getattr(servidor, f"aviso_{metrica}")
        if aviso is not None and aviso > critico:
            setattr(servidor, f"aviso_{metrica}", critico)

    db.commit()
    return {"mensaje": "Umbrales actualizados correctamente"}


@router.put("/{servidor_id}/reglas-alerta", response_model=MensajeResponse)
def actualizar_reglas_alerta(
    reglas: ReglasAlertaUpdate,
    db: Session = Depends(get_db),
    servidor: Servidor = Depends(get_servidor_admin)
):
    """
    Límites de aviso y críticos de cada métrica, cuánto tiempo deben superarse para alertar,
    si se avisa cuando el agente deja de enviar datos y los umbrales dinámicos (anomalías y
    sensibilidad). Solo accesible por administradores.
    """
    estaban_activas = servidor.anomalias_activas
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
    servidor: Servidor = Depends(get_servidor_admin)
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
    db.commit()
    return {"mensaje": mensaje, "silenciado_hasta": servidor.silenciado_hasta}


@router.put("/{servidor_id}/asignar-usuarios", response_model=MensajeResponse)
def asignar_usuarios_a_servidor(
    request: AsignarUsuariosRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_admin),
    servidor: Servidor = Depends(get_servidor_admin)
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

    servidor.usuarios_con_acceso = usuarios_a_asignar
    db.commit()

    return {"mensaje": "Accesos actualizados correctamente"}


# -------------------------------------------------------------------
# INFORMES PDF
# -------------------------------------------------------------------
PERIODO_INFORME = Query("24h", pattern="^(24h|7d|30d)$", description="Periodo del informe: 24h, 7d o 30d")


def _respuesta_pdf(pdf, nombre: str) -> StreamingResponse:
    # Solo caracteres seguros en la cabecera Content-Disposition (evita inyectar cabeceras);
    # las letras con tilde se quedan sin ella: «Logística» → «Logistica»
    ascii_ = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode()
    limpio = re.sub(r"_+", "_", re.sub(r"[^A-Za-z0-9_-]", "_", ascii_)).strip("_") or "informe"
    return StreamingResponse(pdf, media_type="application/pdf",
                             headers={"Content-Disposition": f'attachment; filename="{limpio}.pdf"'})


@router.get("/reporte-pdf")
def descargar_informe_general(
    periodo: str = PERIODO_INFORME,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    """
    Informe PDF de la infraestructura: los servidores que el usuario puede ver (todos los de la
    empresa si es administrador; los asignados si es técnico), de peor a mejor.
    """
    servidores = crud_servidor.query_servidores_visibles(db, current_user).order_by(Servidor.nombre).all()
    if not servidores:
        raise HTTPException(status_code=404, detail="No hay servidores de los que hacer el informe.")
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
    servidor: Servidor = Depends(get_servidor_permitido)
):
    """
    Informe PDF de un servidor en el periodo elegido: diagnóstico, recursos con gráficas,
    discos, alertas y servicios vigilados. Solo para usuarios que pueden ver el servidor.
    """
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
):
    """Sustituye la lista de servicios vigilados del servidor (solo administradores)."""
    return crud_servicio.actualizar_vigilados(db, servidor, datos.servicios)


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
):
    """Crea una comprobación HTTP; queda vigilada y el agente la ejecuta desde el próximo minuto."""
    return crud_comprobacion.crear(db, servidor, datos)


@router.put("/{servidor_id}/comprobaciones/{comprobacion_id}", response_model=ComprobacionResponse)
def actualizar_comprobacion(
    comprobacion_id: int,
    datos: ComprobacionCrear,
    db: Session = Depends(get_db),
    servidor: Servidor = Depends(get_servidor_admin),
):
    return crud_comprobacion.actualizar(db, servidor, comprobacion_id, datos)


@router.delete("/{servidor_id}/comprobaciones/{comprobacion_id}", status_code=status.HTTP_204_NO_CONTENT)
def borrar_comprobacion(
    comprobacion_id: int,
    db: Session = Depends(get_db),
    servidor: Servidor = Depends(get_servidor_admin),
):
    crud_comprobacion.borrar(db, servidor, comprobacion_id)


# -------------------------------------------------------------------
# EDITAR NOMBRE DEL SERVIDOR
# -------------------------------------------------------------------
@router.put("/{servidor_id}", response_model=MensajeResponse, status_code=status.HTTP_200_OK)
def actualizar_servidor(
    datos: ServidorUpdate,
    db: Session = Depends(get_db),
    servidor: Servidor = Depends(get_servidor_admin)
):
    """Permite a un administrador actualizar el nombre de un servidor de su empresa."""
    servidor.nombre = datos.nombre
    db.commit()
    return {"mensaje": "Nombre del servidor actualizado correctamente."}


# -------------------------------------------------------------------
# ELIMINAR SERVIDOR (Y SUS MÉTRICAS)
# -------------------------------------------------------------------
@router.delete("/{servidor_id}", response_model=MensajeResponse, status_code=status.HTTP_200_OK)
def eliminar_servidor(
    db: Session = Depends(get_db),
    servidor: Servidor = Depends(get_servidor_admin)
):
    """
    Elimina un servidor y toda su información asociada.
    Las métricas y alertas las borra la base de datos (ON DELETE CASCADE).
    """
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
):
    """
    Pide reiniciar, parar o arrancar un servicio vigilado (solo administradores). El agente la
    recoge en su siguiente envío de métricas; el resultado se consulta en /api/servicios/acciones.
    """
    return crud_accion.respuesta(crud_accion.crear(db, servidor, current_user, datos))
