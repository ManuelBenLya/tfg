import os

# La configuración exige secretos (sin valores por defecto). Se definen ANTES de importar
# la aplicación; DATABASE_URL apunta a SQLite para no depender de PostgreSQL en las pruebas.
os.environ["SECRET_KEY"] = "clave-de-pruebas-" + "x" * 32
os.environ["MASTER_SECRET_KEY"] = "maestra-de-pruebas-123"
os.environ["DATABASE_URL"] = "sqlite://"
# La limpieza periódica (retención) se prueba llamándola directamente, no en segundo plano
os.environ["MANTENIMIENTO_AUTOMATICO"] = "false"

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.core.tiempo import ahora_utc
from app.db.database import Base, get_db
from app.core.limitador import limitador
from app.services import alertas_servicios, motor_alertas

MASTER_KEY = os.environ["MASTER_SECRET_KEY"]

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)


@event.listens_for(engine, "connect")
def _activar_claves_foraneas(conexion, _):
    # SQLite no aplica ON DELETE CASCADE salvo que se active (PostgreSQL siempre lo hace)
    conexion.execute("PRAGMA foreign_keys=ON")


# Mismo comportamiento que la sesión real de la app (expire_on_commit=False)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, expire_on_commit=False)


@pytest.fixture(scope="function")
def db_session():
    """Crea una nueva base de datos limpia para cada prueba y la destruye al finalizar."""
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture(autouse=True)
def limitador_limpio():
    """El limitador de intentos de login vive en memoria: se vacía entre pruebas."""
    limitador.reiniciar()
    yield
    limitador.reiniciar()


@pytest.fixture(scope="function")
def notificaciones(monkeypatch):
    """
    Sustituye el envío real de notificaciones (email/Discord/Slack) y registra las llamadas:
    (id del servidor, texto con una línea por evento, eventos).
    """
    enviadas = []
    registrar = lambda db, servidor, eventos: enviadas.append(
        (servidor.id, "\n".join(e.linea for e in eventos), list(eventos))
    )
    monkeypatch.setattr(motor_alertas, "enviar_notificaciones_alerta", registrar)
    monkeypatch.setattr(alertas_servicios, "enviar_notificaciones_alerta", registrar)
    return enviadas


@pytest.fixture(scope="function")
def client(db_session, monkeypatch, notificaciones):
    """Cliente HTTP contra la app con la BD de pruebas inyectada."""
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    # Las tareas en segundo plano abren su propia sesión: que usen también la BD de pruebas
    monkeypatch.setattr(motor_alertas, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(alertas_servicios, "SessionLocal", TestingSessionLocal)
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


# -------------------------------------------------------------------
# Helper para montar escenarios a través de la propia API
# -------------------------------------------------------------------
class Api:
    def __init__(self, client):
        self.client = client

    @staticmethod
    def auth(token: str) -> dict:
        return {"Authorization": f"Bearer {token}"}

    def login(self, email: str, password: str) -> str:
        r = self.client.post("/api/usuarios/login", data={"username": email, "password": password})
        assert r.status_code == 200, r.text
        return r.json()["access_token"]

    def crear_empresa(self, nombre: str, email: str, password: str = "Password123!") -> str:
        """Da de alta una empresa con su admin (vía clave maestra) y devuelve el JWT del admin."""
        r = self.client.post(
            "/api/usuarios/crear-empresa-master",
            json={"nombre_empresa": nombre, "email": email, "password": password},
            headers={"x-master-key": MASTER_KEY},
        )
        assert r.status_code == 201, r.text
        return self.login(email, password)

    def crear_empleado(self, token_admin: str, email: str, rol: str = "usuario", password: str = "Password123!"):
        """Crea un empleado desde un admin y devuelve (id, JWT) del empleado."""
        r = self.client.post(
            "/api/usuarios/empleados",
            json={"email": email, "password": password, "rol": rol},
            headers=self.auth(token_admin),
        )
        assert r.status_code == 201, r.text
        token = self.login(email, password)
        me = self.client.get("/api/usuarios/me", headers=self.auth(token)).json()
        return me["id"], token

    def crear_servidor(self, token_admin: str, nombre: str = "SRV-01") -> dict:
        """Registra un servidor desde un admin y devuelve el JSON de respuesta (incluye token_auth)."""
        r = self.client.post(
            "/api/servidores/",
            json={"nombre": nombre, "ip_direccion": "10.0.0.1"},
            headers=self.auth(token_admin),
        )
        assert r.status_code == 201, r.text
        return r.json()

    @staticmethod
    def metrica(**valores) -> dict:
        """Lectura de hardware 'sana' por defecto; se sobrescriben los campos indicados."""
        base = {
            "cpu_usage_pct": 10.0,
            "ram_usage_mb": 1000.0,
            "ram_total_mb": 8000.0,
            "disk_usage_pct": 20.0,
            "network_latency_ms": 15.0,
        }
        base.update(valores)
        return base

    def enviar_metrica(self, token_servidor: str, **valores):
        return self.client.post(
            "/api/metricas/", json=self.metrica(**valores), headers={"x-server-token": token_servidor}
        )

    def enviar_sostenida(self, token_servidor: str, minutos: float = 5, cada: int = 30, **valores):
        """
        Lecturas iguales durante los últimos `minutos` (una cada `cada` segundos, terminando
        ahora): las alertas de métricas solo saltan si el problema se mantiene en el tiempo.
        """
        ahora = ahora_utc()
        pasos = int(minutos * 60 // cada)
        for i in range(pasos, -1, -1):
            lectura = self.metrica(**valores)
            lectura["tiempo"] = (ahora - timedelta(seconds=i * cada)).isoformat()
            r = self.client.post("/api/metricas/", json=lectura, headers={"x-server-token": token_servidor})
            assert r.status_code == 201, r.text


@pytest.fixture
def api(client) -> Api:
    return Api(client)
