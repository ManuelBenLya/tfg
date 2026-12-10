import uuid
from sqlalchemy import Column, String, Integer, Boolean, DateTime, ForeignKey, Table, Float, JSON, UniqueConstraint
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.db.database import Base


# Tabla intermedia Many-to-Many que implementa el control de acceso granular:
# qué usuarios concretos pueden supervisar qué servidores dentro de su empresa
usuario_servidor = Table(
    "usuario_servidor",
    Base.metadata,
    Column("usuario_id", UUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="CASCADE"), primary_key=True),
    Column("servidor_id", UUID(as_uuid=True), ForeignKey("servidores.id", ondelete="CASCADE"), primary_key=True),
)


class Empresa(Base):
    """Modelo del tenant. Cada empresa opera en aislamiento lógico con sus propios datos."""
    __tablename__ = "empresas"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    nombre = Column(String, unique=True, nullable=False)
    fecha_registro = Column(DateTime(timezone=True), server_default=func.now())

    # Configuración SMTP individual por empresa para el envío de alertas por correo
    smtp_host = Column(String, nullable=True)
    smtp_port = Column(Integer, nullable=True)
    smtp_user = Column(String, nullable=True)
    smtp_password = Column(String, nullable=True)
    smtp_from = Column(String, nullable=True)

    # Al eliminar una empresa se eliminan en cascada sus datos. passive_deletes=True delega
    # el borrado en el ON DELETE CASCADE de la base de datos, en lugar de cargar en memoria
    # todos los objetos hijos para borrarlos uno a uno.
    usuarios = relationship("Usuario", back_populates="empresa", cascade="all, delete-orphan", passive_deletes=True)
    servidores = relationship("Servidor", back_populates="empresa", cascade="all, delete-orphan", passive_deletes=True)


class Usuario(Base):
    """Modelo de usuario del sistema con soporte para roles (admin/usuario) y webhooks de notificación."""
    __tablename__ = "usuarios"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    empresa_id = Column(UUID(as_uuid=True), ForeignKey("empresas.id", ondelete="CASCADE"), nullable=False)
    email = Column(String, unique=True, nullable=False)
    password_hash = Column(String, nullable=False)
    rol = Column(String, default="usuario")
    discord_webhook = Column(String, nullable=True)
    slack_webhook = Column(String, nullable=True)
    recibir_alertas_email = Column(Boolean, default=True)

    empresa = relationship("Empresa", back_populates="usuarios")
    servidores_supervisados = relationship(
        "Servidor", 
        secondary=usuario_servidor, 
        back_populates="usuarios_con_acceso"
    )


class Servidor(Base):
    """Modelo de servidor monitorizado con umbrales de alerta personalizables por máquina."""
    __tablename__ = "servidores"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    empresa_id = Column(UUID(as_uuid=True), ForeignKey("empresas.id", ondelete="CASCADE"), nullable=False)
    nombre = Column(String, nullable=False)
    ip_direccion = Column(String, nullable=False)
    # token_auth almacena el hash SHA-256 del token; el texto plano solo se muestra al crear
    token_auth = Column(String, unique=True, nullable=False)
    estado = Column(String, nullable=False, default="Offline")

    # Umbrales de alerta. CPU, RAM y disco en porcentaje (%); red en milisegundos.
    # (umbral_ram era antes un valor absoluto en MB, que no servía para máquinas de distinto tamaño)
    umbral_cpu = Column(Float, default=90.0)
    umbral_ram = Column(Float, default=90.0)
    umbral_disco = Column(Float, default=90.0)
    umbral_red = Column(Float, default=500.0)

    # Última lista completa de servicios del sistema que envió el agente (systemd o servicios
    # de Windows). Solo se guarda la foto más reciente: sirve para elegir cuáles vigilar.
    servicios_json = Column(JSON, nullable=True)
    servicios_actualizado = Column(DateTime, nullable=True)  # UTC sin zona

    empresa = relationship("Empresa", back_populates="servidores")
    usuarios_con_acceso = relationship("Usuario", secondary=usuario_servidor, back_populates="servidores_supervisados")
    # passive_deletes=True: un servidor puede tener cientos de miles de métricas; sin esta opción
    # SQLAlchemy las cargaría todas en memoria para borrarlas una a una al eliminar el servidor
    metricas = relationship("MetricaHardware", back_populates="servidor", cascade="all, delete-orphan", passive_deletes=True)
    alertas = relationship("Alerta", back_populates="servidor", cascade="all, delete-orphan", passive_deletes=True)
    servicios_vigilados = relationship(
        "ServicioVigilado", back_populates="servidor", cascade="all, delete-orphan", passive_deletes=True
    )
    comprobaciones_http = relationship(
        "ComprobacionHttp", back_populates="servidor", cascade="all, delete-orphan", passive_deletes=True,
        order_by="ComprobacionHttp.nombre",
    )
    acciones_servicio = relationship(
        "AccionServicio", back_populates="servidor", cascade="all, delete-orphan", passive_deletes=True
    )


class MetricaHardware(Base):
    """
    Modelo de series temporales para métricas de hardware.
    Clave primaria compuesta (tiempo, servidor_id) compatible con hypertables de TimescaleDB.
    """
    __tablename__ = "metricas_hardware"

    # UTC sin zona horaria (ver app/core/tiempo.py)
    tiempo = Column(DateTime, primary_key=True)
    servidor_id = Column(UUID(as_uuid=True), ForeignKey("servidores.id", ondelete="CASCADE"), primary_key=True)
    
    cpu_usage_pct = Column(Float)
    ram_usage_mb = Column(Float)
    # RAM total de la máquina: permite calcular el % de uso (nulo en lecturas de agentes antiguos)
    ram_total_mb = Column(Float, nullable=True)
    disk_usage_pct = Column(Float)
    disk_os_gb = Column(Float, default=0.0)
    disk_db_gb = Column(Float, default=0.0)
    disk_logs_gb = Column(Float, default=0.0)
    disk_free_gb = Column(Float, default=0.0)
    network_latency_ms = Column(Float)
    discos_json = Column(JSON, nullable=True)

    servidor = relationship("Servidor", back_populates="metricas")

    @property
    def ram_usage_pct(self) -> float | None:
        """Porcentaje de RAM en uso; None si el agente no envió la RAM total."""
        if not self.ram_total_mb or self.ram_usage_mb is None:
            return None
        return round(self.ram_usage_mb * 100.0 / self.ram_total_mb, 2)


class Alerta(Base):
    """Modelo de alertas generadas automáticamente cuando una métrica supera su umbral."""
    __tablename__ = "alertas"

    id = Column(Integer, primary_key=True, index=True)
    servidor_id = Column(UUID(as_uuid=True), ForeignKey("servidores.id", ondelete="CASCADE"), index=True)
    mensaje = Column(String, nullable=False)
    leida = Column(Boolean, default=False)
    tiempo = Column(DateTime(timezone=True), server_default=func.now())

    servidor = relationship("Servidor", back_populates="alertas")


class ServicioVigilado(Base):
    """
    Servicio que un administrador ha decidido vigilar en un servidor: del sistema, de Docker,
    de Kubernetes o una comprobación HTTP. Guarda su último estado conocido; cuando pasa a
    fallido, degradado, detenido o deja de existir se crea una alerta.
    """
    __tablename__ = "servicios_vigilados"
    __table_args__ = (UniqueConstraint("servidor_id", "origen", "nombre", name="uq_servicio_vigilado"),)

    id = Column(Integer, primary_key=True)
    servidor_id = Column(UUID(as_uuid=True), ForeignKey("servidores.id", ondelete="CASCADE"), nullable=False, index=True)
    origen = Column(String(20), nullable=False, default="sistema", server_default="sistema")  # sistema, docker, kubernetes, http
    nombre = Column(String(255), nullable=False)
    descripcion = Column(String(500), nullable=True)
    # activo, degradado, detenido, fallido, iniciando, deteniendo, recargando, pausado o no_encontrado.
    # Nulo hasta que el agente informe por primera vez.
    estado = Column(String(20), nullable=True)
    arranque = Column(String(20), nullable=True)  # automatico, manual o deshabilitado
    detalle = Column(JSON, nullable=True)  # imagen, réplicas, reinicios, código HTTP... (último informe)
    actualizado = Column(DateTime, nullable=True)  # último informe del agente (UTC sin zona)
    cambio_estado = Column(DateTime, nullable=True)  # desde cuándo está en el estado actual

    servidor = relationship("Servidor", back_populates="servicios_vigilados")


class ComprobacionHttp(Base):
    """
    URL que el agente del servidor pide cada minuto (p. ej. http://localhost:8080/health) para
    saber si una aplicación responde de verdad. Su resultado llega como un servicio de origen
    "http", que se vigila automáticamente.
    """
    __tablename__ = "comprobaciones_http"
    __table_args__ = (UniqueConstraint("servidor_id", "nombre", name="uq_comprobacion_http"),)

    id = Column(Integer, primary_key=True)
    servidor_id = Column(UUID(as_uuid=True), ForeignKey("servidores.id", ondelete="CASCADE"), nullable=False, index=True)
    nombre = Column(String(100), nullable=False)
    url = Column(String(500), nullable=False)
    codigo_esperado = Column(Integer, nullable=True)  # Nulo: vale cualquier 2xx o 3xx
    latencia_max_ms = Column(Integer, nullable=True)  # Nulo: sin límite de latencia
    creada = Column(DateTime, nullable=True)

    servidor = relationship("Servidor", back_populates="comprobaciones_http")


class AccionServicio(Base):
    """
    Orden de reiniciar, parar o arrancar un servicio vigilado, pedida desde el panel por un
    administrador. El agente la recoge en la respuesta a su siguiente envío de métricas (nunca
    escucha conexiones) y devuelve el resultado. La tabla es también el registro de auditoría.
    """
    __tablename__ = "acciones_servicio"

    id = Column(Integer, primary_key=True)
    servidor_id = Column(UUID(as_uuid=True), ForeignKey("servidores.id", ondelete="CASCADE"), nullable=False, index=True)
    usuario_id = Column(UUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True)
    usuario_email = Column(String(255), nullable=True)  # Se conserva aunque se borre el usuario
    origen = Column(String(20), nullable=False)
    nombre = Column(String(255), nullable=False)
    accion = Column(String(20), nullable=False)  # reiniciar, parar o arrancar
    # pendiente -> enviada -> completada o fallida; caducada si el agente no la recoge o no responde
    estado = Column(String(20), nullable=False, default="pendiente")
    resultado = Column(String(500), nullable=True)
    creada = Column(DateTime, nullable=False)
    enviada = Column(DateTime, nullable=True)
    terminada = Column(DateTime, nullable=True)

    servidor = relationship("Servidor", back_populates="acciones_servicio")
