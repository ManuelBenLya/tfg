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
  umbral_cpu: number | null;
  umbral_ram: number | null;
  umbral_disco: number | null;
  umbral_red: number | null;
  usuarios_con_acceso: UsuarioResumen[];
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
}

export interface SerieMetricas {
  rango: Rango;
  intervalo_segundos: number;
  puntos: PuntoSerie[];
}

export interface Alerta {
  id: number;
  servidor_id: string;
  servidor_nombre: string;
  mensaje: string;
  leida: boolean;
  tiempo: string;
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

// Servicios del sistema (systemd o servicios de Windows) que informa el agente
export type EstadoServicio =
  | 'activo' | 'detenido' | 'fallido' | 'iniciando' | 'deteniendo' | 'recargando' | 'pausado' | 'no_encontrado';
export type Arranque = 'automatico' | 'manual' | 'deshabilitado';

export interface ServicioDisponible {
  nombre: string;
  descripcion: string | null;
  estado: EstadoServicio;
  arranque: Arranque | null;
  vigilado: boolean;
}

export interface ServicioVigilado {
  id: number;
  servidor_id: string;
  servidor_nombre: string;
  nombre: string;
  descripcion: string | null;
  estado: EstadoServicio | null; // null: el agente aún no ha informado
  arranque: Arranque | null;
  actualizado: string | null;
  cambio_estado: string | null;
}

export interface ServiciosServidor {
  actualizado: string | null;
  disponibles: ServicioDisponible[];
  vigilados: ServicioVigilado[];
}
