export type Rol = 'admin' | 'usuario';

export interface UsuarioResumen {
  id: string;
  email: string;
  rol: Rol;
}

export interface Usuario extends UsuarioResumen {
  empresa_id: string;
  discord_webhook: string | null;
  slack_webhook: string | null;
  recibir_alertas_email: boolean | null;
}

export interface Servidor {
  id: string;
  nombre: string;
  ip_direccion: string;
  estado: 'Online' | 'Offline' | string;
  // Reglas de alerta: los umbral_* son los límites críticos; los aviso_*, los de aviso.
  // CPU, RAM y disco en %, latencia en ms.
  umbral_cpu: number | null;
  umbral_ram: number | null;
  umbral_disco: number | null;
  umbral_red: number | null;
  aviso_cpu: number | null;
  aviso_ram: number | null;
  aviso_disco: number | null;
  aviso_red: number | null;
  alerta_duracion_min: number;
  alerta_desconexion: boolean;
  /** Mantenimiento: hasta esta fecha las alertas no se notifican. */
  silenciado_hasta: string | null;
  /** Umbrales dinámicos: avisar de valores inusuales para la hora. */
  anomalias_activas: boolean;
  sensibilidad: Sensibilidad;
  usuarios_con_acceso: UsuarioResumen[];
}

export type Sensibilidad = 'baja' | 'media' | 'alta';
export type MetricaDinamica = 'cpu' | 'ram' | 'red';
export type EstadoFranja = 'aprendiendo' | 'irregular' | 'cubierta' | 'lista';

/** Lo normal de una métrica en una franja horaria (hora del día, laborable o fin de semana). */
export interface FranjaLineaBase {
  metrica: MetricaDinamica;
  franja: number;
  descripcion: string;
  estado: EstadoFranja;
  q05: number;
  q50: number;
  q95: number;
  /** Por encima de esto, el valor es inusual para la hora. */
  limite: number;
  muestras: number;
  dias: number;
}

export interface LineaBase {
  anomalias_activas: boolean;
  sensibilidad: Sensibilidad;
  calculada_en: string | null;
  muestras_minimas: number;
  dias_minimos: number;
  franja_actual: number;
  descripcion_franja_actual: string;
  actual: FranjaLineaBase[];
  resumen: ({ metrica: MetricaDinamica } & Record<EstadoFranja, number>)[];
}

export interface Disco {
  device: string;
  usage_pct: number;
  free_gb: number;
  os_gb?: number;
  db_gb?: number;
  logs_gb?: number;
}

export interface Metrica {
  servidor_id: string;
  tiempo: string;
  cpu_usage_pct: number;
  ram_usage_mb: number;
  ram_total_mb: number | null;
  ram_usage_pct: number | null;
  disk_usage_pct: number;
  disk_os_gb: number | null;
  disk_db_gb: number | null;
  disk_logs_gb: number | null;
  disk_free_gb: number | null;
  network_latency_ms: number | null;
  discos_json: Disco[] | null;
}

export type Rango = '15m' | '1h' | '24h' | '7d';

export interface PuntoSerie {
  tiempo: string;
  cpu_usage_pct: number | null;
  ram_usage_mb: number | null;
  ram_usage_pct: number | null;
  disk_usage_pct: number | null;
  network_latency_ms: number | null;
  muestras: number;
  // Banda de lo normal para la hora (solo con un servidor elegido y la franja ya aprendida)
  banda_cpu_min: number | null;
  banda_cpu_max: number | null;
  banda_ram_min: number | null;
  banda_ram_max: number | null;
  banda_red_min: number | null;
  banda_red_max: number | null;
}

export interface SerieMetricas {
  rango: Rango;
  intervalo_segundos: number;
  puntos: PuntoSerie[];
}

export type GravedadAlerta = 'aviso' | 'critico';
export type TipoAlerta = 'umbral' | 'anomalia' | 'servicio' | 'conexion';

/** Un problema con principio y fin: se abre, puede subir a crítico y se resuelve (sola o a mano). */
export interface Alerta {
  id: number;
  servidor_id: string;
  servidor_nombre: string;
  /** Qué problema es: cpu, ram, disco, red, conexion o servicio:<origen>:<nombre>. */
  clave: string;
  tipo: TipoAlerta | string;
  gravedad: GravedadAlerta;
  estado: 'activa' | 'resuelta';
  mensaje: string;
  valor: number | null;
  limite: number | null;
  /** Cuándo empezó el problema. */
  tiempo: string;
  ultima_vez: string | null;
  resuelta_en: string | null;
  resolucion: 'automatica' | 'manual' | 'sin_vigilancia' | 'migracion' | null;
  reconocida_por: string | null;
  reconocida_en: string | null;
  silenciada: boolean;
}

export interface ConfiguracionSmtp {
  smtp_host: string | null;
  smtp_port: number | null;
  smtp_user: string | null;
  smtp_from: string | null;
  has_password: boolean;
}

export interface Mensaje {
  mensaje: string;
}

// Servicios que informa el agente: del sistema (systemd o Windows), contenedores de Docker,
// workloads de Kubernetes y comprobaciones HTTP definidas en el panel
export type Origen = 'sistema' | 'docker' | 'kubernetes' | 'http';
export type EstadoServicio =
  | 'activo' | 'degradado' | 'detenido' | 'fallido' | 'iniciando' | 'deteniendo' | 'recargando' | 'pausado' | 'no_encontrado';
export type Arranque = 'automatico' | 'manual' | 'deshabilitado';
export type AccionServicio = 'reiniciar' | 'parar' | 'arrancar';
/** Datos informativos del último informe: imagen, réplicas, reinicios, código HTTP, latencia... */
export type DetalleServicio = Record<string, string | number | boolean | null>;

export interface ServicioDisponible {
  origen: Origen;
  nombre: string;
  descripcion: string | null;
  estado: EstadoServicio;
  arranque: Arranque | null;
  detalle: DetalleServicio | null;
  acciones: AccionServicio[];
  vigilado: boolean;
}

export interface ServicioVigilado {
  id: number;
  servidor_id: string;
  servidor_nombre: string;
  origen: Origen;
  nombre: string;
  descripcion: string | null;
  estado: EstadoServicio | null; // null: el agente aún no ha informado
  arranque: Arranque | null;
  detalle: DetalleServicio | null;
  acciones: AccionServicio[]; // Las que el agente admite ahora (vacío si no tiene las acciones permitidas)
  actualizado: string | null;
  cambio_estado: string | null;
}

export interface ServicioRef {
  origen: Origen;
  nombre: string;
}

export interface DatosComprobacion {
  nombre: string;
  url: string;
  codigo_esperado: number | null; // null: vale cualquier 2xx o 3xx
  latencia_max_ms: number | null; // null: sin límite
}

export type EstadoAccion = 'pendiente' | 'enviada' | 'completada' | 'fallida' | 'caducada';

/** Acción pedida desde el panel sobre un servicio vigilado (también es el registro de auditoría). */
export interface AccionRegistro {
  id: number;
  servidor_id: string;
  servidor_nombre: string;
  origen: Origen;
  nombre: string;
  accion: AccionServicio;
  estado: EstadoAccion;
  resultado: string | null;
  usuario_email: string | null;
  creada: string;
  enviada: string | null;
  terminada: string | null;
}

export interface ComprobacionHttp extends DatosComprobacion {
  id: number;
  servidor_id: string;
}

export interface ServiciosServidor {
  actualizado: string | null;
  disponibles: ServicioDisponible[];
  vigilados: ServicioVigilado[];
}
