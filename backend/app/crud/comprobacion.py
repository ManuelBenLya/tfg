"""
Comprobaciones HTTP: URLs que el agente pide cada minuto desde el propio servidor. Cada una se
vigila automáticamente como un servicio de origen "http" con el mismo nombre.
"""
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.tiempo import a_utc_sin_zona, ahora_utc
from app.crud import servicio as crud_servicio
from app.models.models import ComprobacionHttp, Servidor
from app.schemas.servicio import MAX_COMPROBACIONES_POR_SERVIDOR, ComprobacionCrear


def _nombre_libre(servidor: Servidor, nombre: str, excepto: int | None = None) -> None:
    if any(c.nombre.lower() == nombre.lower() and c.id != excepto for c in servidor.comprobaciones_http):
        raise HTTPException(status_code=409, detail=f"Ya hay una comprobación llamada «{nombre}» en este servidor.")


def crear(db: Session, servidor: Servidor, datos: ComprobacionCrear) -> ComprobacionHttp:
    if len(servidor.comprobaciones_http) >= MAX_COMPROBACIONES_POR_SERVIDOR:
        raise HTTPException(status_code=400, detail=f"Como mucho {MAX_COMPROBACIONES_POR_SERVIDOR} comprobaciones por servidor.")
    _nombre_libre(servidor, datos.nombre)
    comprobacion = ComprobacionHttp(servidor_id=servidor.id, creada=a_utc_sin_zona(ahora_utc()), **datos.model_dump())
    servidor.comprobaciones_http.append(comprobacion)
    crud_servicio.vigilar(servidor, "http", datos.nombre)
    db.commit()
    db.refresh(comprobacion)
    return comprobacion


def obtener(servidor: Servidor, comprobacion_id: int) -> ComprobacionHttp:
    for comprobacion in servidor.comprobaciones_http:
        if comprobacion.id == comprobacion_id:
            return comprobacion
    raise HTTPException(status_code=404, detail="Comprobación no encontrada.")


def actualizar(db: Session, servidor: Servidor, comprobacion_id: int, datos: ComprobacionCrear) -> ComprobacionHttp:
    comprobacion = obtener(servidor, comprobacion_id)
    _nombre_libre(servidor, datos.nombre, excepto=comprobacion.id)
    if datos.nombre != comprobacion.nombre:
        # Al cambiar el nombre se vigila como un servicio nuevo: su estado llegará en el próximo informe
        crud_servicio.dejar_de_vigilar(db, servidor, "http", comprobacion.nombre)
        crud_servicio.vigilar(servidor, "http", datos.nombre)
    for campo, valor in datos.model_dump().items():
        setattr(comprobacion, campo, valor)
    db.commit()
    db.refresh(comprobacion)
    return comprobacion


def borrar(db: Session, servidor: Servidor, comprobacion_id: int) -> None:
    comprobacion = obtener(servidor, comprobacion_id)
    crud_servicio.dejar_de_vigilar(db, servidor, "http", comprobacion.nombre)
    servidor.comprobaciones_http.remove(comprobacion)
    db.commit()
