import uuid
from sqlalchemy import Column, String, Integer, Boolean, DateTime, ForeignKey, Index, Table, Float, JSON, UniqueConstraint, text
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

    # Reglas de alerta. CPU, RAM y disco en porcentaje (%); red en milisegundos.
    # Cada métrica tiene dos límites: los umbral_* son los críticos (los únicos que existían antes)
    # y los aviso_* los de aviso. Un límite solo salta si se supera de forma sostenida durante
    # alerta_duracion_min minutos (ver app/services/motor_alertas.py).
    umbral_cpu = Column(Float, default=95.0)
    umbral_ram = Column(Float, default=95.0)
    umbral_disco = Column(Float, default=95.0)
    umbral_red = Column(Float, default=1000.0)
    aviso_cpu = Column(Float, default=80.0)
    aviso_ram = Column(Float, default=85.0)
    aviso_disco = Column(Float, default=85.0)
    aviso_red = Column(Float, default=300.0)
    alerta_duracion_min = Column(Integer, nullable=False, default=5, server_default="5")
    # Alerta si el agente deja de enviar datos (se puede quitar en equipos que se apagan a diario)
    alerta_desconexion = Column(Boolean, nullable=False, default=True, server_default=text("true"))
    # Mantenimiento: hasta esta fecha las alertas se registran pero no se notifican
    silenciado_hasta = Column(DateTime(timezone=True), nullable=True)
    # Umbrales dinámicos: avisar de valores inusuales para la hora (app/services/lineas_base.py)
    anomalias_activas = Column(Boolean, nullable=False, default=True, server_default=text("true"))
    sensibilidad = Column(String(10), nullable=False, default="media", server_default="media")  # baja, media o alta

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
    lineas_base = relationship("LineaBase", cascade="all, delete-orphan", passive_deletes=True)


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
    """
    Un problema de un servidor, con principio y fin: se abre cuando se cumple su condición,
    se actualiza mientras dura (puede subir de aviso a crítico) y se resuelve sola cuando
    desaparece, o a mano. Cada problema tiene una clave ("cpu", "conexion",
    "servicio:docker:web"...) y solo puede haber una alerta activa por servidor y clave.
    """
    __tablename__ = "alertas"
    __table_args__ = (
        # Garantiza "una activa por problema" aunque dos lecturas se evalúen a la vez
        Index(
            "uq_alertas_activa", "servidor_id", "clave", unique=True,
            postgresql_where=text("estado = 'activa'"), sqlite_where=text("estado = 'activa'"),
        ),
        Index("ix_alertas_servidor_estado", "servidor_id", "estado"),
    )

    id = Column(Integer, primary_key=True, index=True)
    servidor_id = Column(UUID(as_uuid=True), ForeignKey("servidores.id", ondelete="CASCADE"), index=True)
    clave = Column(String(400), nullable=False)
    tipo = Column(String(20), nullable=False)  # umbral, anomalia, servicio o conexion
    gravedad = Column(String(10), nullable=False)  # aviso o critico
    estado = Column(String(10), nullable=False, default="activa")  # activa o resuelta
    mensaje = Column(String, nullable=False)
    valor = Column(Float, nullable=True)  # Último valor medido (media de la ventana)
    limite = Column(Float, nullable=True)  # Límite superado
    tiempo = Column(DateTime(timezone=True), server_default=func.now())  # Cuándo empezó
    ultima_vez = Column(DateTime(timezone=True), nullable=True)  # Última vez que se cumplía
    resuelta_en = Column(DateTime(timezone=True), nullable=True)
    resolucion = Column(String(20), nullable=True)  # automatica, manual, sin_vigilancia o migracion
    reconocida_por_id = Column(UUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True)
    reconocida_por_email = Column(String(255), nullable=True)  # Se conserva aunque se borre el usuario
    reconocida_en = Column(DateTime(timezone=True), nullable=True)
    # Abierta con el servidor en mantenimiento: no se notificó
    silenciada = Column(Boolean, nullable=False, default=False, server_default=text("false"))

    servidor = relationship("Servidor", back_populates="alertas")


class LineaBase(Base):
    """
    Lo normal en un servidor para una métrica en una franja horaria (hora del día, laborable o
    fin de semana): percentiles de las medias de 10 minutos de los últimos 28 días. Se
    recalcula cada hora (app/services/lineas_base.py).
    """
    __tablename__ = "lineas_base"

    servidor_id = Column(UUID(as_uuid=True), ForeignKey("servidores.id", ondelete="CASCADE"), primary_key=True)
    metrica = Column(String(10), primary_key=True)  # cpu, ram o red
    franja = Column(Integer, primary_key=True)  # 0-23 laborables, 24-47 fines de semana
    q05 = Column(Float, nullable=False)
    q50 = Column(Float, nullable=False)
    q95 = Column(Float, nullable=False)
    muestras = Column(Integer, nullable=False)
    dias = Column(Integer, nullable=False)
    estado = Column(String(15), nullable=False)  # aprendiendo, irregular o lista
    calculada_en = Column(DateTime(timezone=True), nullable=False)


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


class RegistroAuditoria(Base):
    """
    Registro de auditoría: quién hizo qué, cuándo y desde dónde en una empresa (cambios de
    configuración, gestión de alertas, accesos e informes). Solo se añaden filas: la API no
    permite editarlas ni borrarlas, y se purgan por antigüedad (RETENCION_AUDITORIA_DIAS).
    Guarda copias del correo del usuario y del nombre del objeto para que sigan siendo
    legibles aunque se borren, y nunca secretos (contraseñas, tokens ni webhooks).
    """
    __tablename__ = "registros_auditoria"
    __table_args__ = (Index("ix_auditoria_empresa_momento", "empresa_id", "momento"),)

    id = Column(Integer, primary_key=True)
    empresa_id = Column(UUID(as_uuid=True), ForeignKey("empresas.id", ondelete="CASCADE"), nullable=False)
    momento = Column(DateTime(timezone=True), nullable=False)
    usuario_id = Column(UUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True)
    usuario_email = Column(String(255), nullable=True)
    categoria = Column(String(20), nullable=False)  # configuracion, alertas, accesos o informes
    accion = Column(String(40), nullable=False)  # p. ej. servidor.reglas (ver app/services/auditoria.py)
    objetivo_tipo = Column(String(20), nullable=True)  # servidor, usuario, alerta o empresa
    objetivo_id = Column(String(64), nullable=True)
    objetivo_nombre = Column(String(255), nullable=True)
    detalle = Column(String(500), nullable=False)
    cambios = Column(JSON, nullable=True)  # [{"campo", "antes", "despues"}] en los cambios de configuración
    ip = Column(String(45), nullable=True)
