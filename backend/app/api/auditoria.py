"""
Consulta del registro de auditoría de la empresa (solo administradores). No hay rutas para
modificarlo ni borrarlo: los registros solo se añaden y se purgan por antigüedad.
"""
import csv
import io
from datetime import datetime
from typing import Literal, Optional
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func, or_
from sqlalchemy.orm import Query as Consulta, Session

from app.api.deps import ip_cliente, nombre_fichero, require_admin
from app.core.tiempo import a_utc
from app.db.database import get_db
from app.models.models import Empresa, RegistroAuditoria, Usuario
from app.schemas.auditoria import PaginaAuditoria
from app.services import auditoria

router = APIRouter(tags=["Auditoría"])

ZONA_HORARIA = ZoneInfo("Europe/Madrid")
MAX_FILAS_CSV = 50_000
NOMBRE_CATEGORIA = {"configuracion": "Configuración", "alertas": "Alertas", "accesos": "Accesos", "informes": "Informes"}
Categoria = Literal["configuracion", "alertas", "accesos", "informes"]


class Filtros:
    """Filtros comunes del listado y de la exportación."""

    def __init__(
        self,
        categoria: Optional[Categoria] = None,
        usuario: Optional[str] = Query(None, max_length=255, description="Correo de quien hizo la acción"),
        servidor_id: Optional[UUID] = None,
        desde: Optional[datetime] = Query(None, description="Desde este momento (incluido)"),
        hasta: Optional[datetime] = Query(None, description="Hasta este momento (sin incluir)"),
        q: Optional[str] = Query(None, max_length=100, description="Texto en el detalle, el objetivo, el usuario o la IP"),
    ):
        self.categoria, self.usuario, self.servidor_id = categoria, usuario, servidor_id
        self.desde, self.hasta, self.q = desde, hasta, q

    def aplicar(self, consulta: Consulta) -> Consulta:
        if self.categoria:
            consulta = consulta.filter(RegistroAuditoria.categoria == self.categoria)
        if self.usuario:
            consulta = consulta.filter(func.lower(RegistroAuditoria.usuario_email) == self.usuario.strip().lower())
        if self.servidor_id:
            consulta = consulta.filter(
                RegistroAuditoria.objetivo_tipo == "servidor", RegistroAuditoria.objetivo_id == str(self.servidor_id)
            )
        if self.desde:
            consulta = consulta.filter(RegistroAuditoria.momento >= a_utc(self.desde))
        if self.hasta:
            consulta = consulta.filter(RegistroAuditoria.momento < a_utc(self.hasta))
        texto = (self.q or "").strip().lower()
        if texto:
            consulta = consulta.filter(or_(*[
                func.lower(columna).contains(texto, autoescape=True)
                for columna in (RegistroAuditoria.detalle, RegistroAuditoria.objetivo_nombre,
                                RegistroAuditoria.usuario_email, RegistroAuditoria.ip)
            ]))
        return consulta


def _consulta(db: Session, admin: Usuario, filtros: Filtros) -> Consulta:
    consulta = db.query(RegistroAuditoria).filter(RegistroAuditoria.empresa_id == admin.empresa_id)
    return filtros.aplicar(consulta).order_by(RegistroAuditoria.momento.desc(), RegistroAuditoria.id.desc())


@router.get("/", response_model=PaginaAuditoria)
def listar_registros(
    filtros: Filtros = Depends(),
    limite: int = Query(50, ge=1, le=200),
    desplazamiento: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    admin: Usuario = Depends(require_admin),
):
    """Registros de la empresa, del más reciente al más antiguo, con los filtros indicados."""
    consulta = _consulta(db, admin, filtros)
    return {
        "total": consulta.order_by(None).count(),
        "registros": [auditoria.respuesta(r) for r in consulta.offset(desplazamiento).limit(limite).all()],
    }


def _celda(valor) -> str:
    """Texto de una celda del CSV. Lo que empieza por = + - @ se escapa para que una hoja de
    cálculo no lo interprete como una fórmula (inyección de CSV)."""
    texto = "" if valor is None else str(valor)
    if texto[:1] in ("=", "+", "-", "@", "\t", "\r"):
        texto = "'" + texto
    return texto


def _texto_cambios(cambios: Optional[list]) -> str:
    def valor(v):
        return "vacío" if v is None else "sí" if v is True else "no" if v is False else v
    return "; ".join(f"{c.get('campo')}: {valor(c.get('antes'))} → {valor(c.get('despues'))}" for c in cambios or [])


@router.get("/exportar")
def exportar_registros(
    filtros: Filtros = Depends(),
    db: Session = Depends(get_db),
    admin: Usuario = Depends(require_admin),
    ip: Optional[str] = Depends(ip_cliente),
):
    """CSV (separado por punto y coma, para Excel en español) con los registros filtrados."""
    registros = _consulta(db, admin, filtros).limit(MAX_FILAS_CSV).all()

    salida = io.StringIO()
    salida.write("﻿")  # BOM: Excel reconoce así el UTF-8 (tildes)
    escritor = csv.writer(salida, delimiter=";")
    escritor.writerow(["Fecha (hora peninsular)", "Usuario", "Categoría", "Acción", "Objetivo", "Detalle", "Cambios", "IP"])
    for r in registros:
        escritor.writerow([_celda(x) for x in (
            a_utc(r.momento).astimezone(ZONA_HORARIA).strftime("%d/%m/%Y %H:%M:%S"), r.usuario_email,
            NOMBRE_CATEGORIA.get(r.categoria, r.categoria), auditoria.ACCIONES.get(r.accion, (None, r.accion))[1],
            r.objetivo_nombre, r.detalle, _texto_cambios(r.cambios), r.ip,
        )])

    auditoria.registrar(db, "auditoria.exportar", usuario=admin, ip=ip,
                        detalle=f"Exportó {len(registros)} registro{'s' if len(registros) != 1 else ''} a CSV")
    db.commit()

    empresa = db.get(Empresa, admin.empresa_id)
    nombre = nombre_fichero(empresa.nombre if empresa else "", "empresa")
    fecha = datetime.now(ZONA_HORARIA).strftime("%Y-%m-%d")
    return StreamingResponse(
        iter([salida.getvalue()]), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="Auditoria_{nombre}_{fecha}.csv"'},
    )
