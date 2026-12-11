import asyncio
import contextlib
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import auditoria, usuarios, servidores, metricas, alertas, servicios
from app.core.config import settings
from app.services.lineas_base import bucle_lineas_base
from app.services.mantenimiento import bucle_mantenimiento
from app.services.motor_alertas import bucle_alertas


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Tareas periódicas mientras la API está en marcha: limpieza de datos antiguos (retención)
    # alertas que no dependen de una lectura (agentes que dejan de enviar datos) y líneas base
    tareas = []
    if settings.MANTENIMIENTO_AUTOMATICO:
        tareas = [
            asyncio.create_task(bucle_mantenimiento()),
            asyncio.create_task(bucle_alertas()),
            asyncio.create_task(bucle_lineas_base()),
        ]
    yield
    for tarea in tareas:
        tarea.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await tarea


app = FastAPI(
    title="API de Monitorización de Infraestructura (SMI)",
    description="Backend centralizado para la gestión de servidores y métricas de hardware.",
    version="1.3.0",
    lifespan=lifespan,
)

# El frontend (Next.js) se sirve desde otro origen, así que hace falta CORS.
# Los orígenes se configuran con CORS_ORIGINS. allow_credentials=False porque la
# autenticación va en la cabecera Authorization, no en cookies.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_lista,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    # El panel lee el nombre del fichero de los informes PDF
    expose_headers=["Content-Disposition"],
)

app.include_router(
    usuarios.router, prefix="/api/usuarios", tags=["Usuarios"]
)
app.include_router(
    servidores.router, prefix="/api/servidores", tags=["Servidores"]
)
app.include_router(metricas.router, prefix="/api/metricas", tags=["Métricas"])
app.include_router(alertas.router, prefix="/api/alertas", tags=["Alertas"])
app.include_router(servicios.router, prefix="/api/servicios", tags=["Servicios"])
app.include_router(auditoria.router, prefix="/api/auditoria", tags=["Auditoría"])


@app.get("/health", tags=["Sistema"])
def health_check():
    return {"estado": "operativo", "mensaje": "Servidor de monitorización activo"}
