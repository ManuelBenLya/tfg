import asyncio
import contextlib
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import usuarios, servidores, metricas, alertas, servicios
from app.core.config import settings
from app.services.mantenimiento import bucle_mantenimiento


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Limpieza periódica de datos antiguos (retención) mientras la API está en marcha
    tarea = asyncio.create_task(bucle_mantenimiento()) if settings.MANTENIMIENTO_AUTOMATICO else None
    yield
    if tarea:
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


@app.get("/health", tags=["Sistema"])
def health_check():
    return {"estado": "operativo", "mensaje": "Servidor de monitorización activo"}
