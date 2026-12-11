import api, { descargarFichero } from './api';
import type { LineaBase, Mensaje, Sensibilidad, Servidor } from './tipos';

export type { Servidor } from './tipos';

// Respuesta del alta: es el único momento en que la API devuelve el token en claro
export interface ServidorCreado extends Servidor {
  token_auth: string;
}

export interface ReglasAlerta {
  aviso_cpu: number;
  umbral_cpu: number;
  aviso_ram: number;
  umbral_ram: number;
  aviso_disco: number;
  umbral_disco: number;
  aviso_red: number;
  umbral_red: number;
  alerta_duracion_min: number;
  alerta_desconexion: boolean;
  anomalias_activas: boolean;
  sensibilidad: Sensibilidad;
}

export const getServidores = async (): Promise<Servidor[]> => {
  const response = await api.get<Servidor[]>('/servidores/');
  return response.data;
};

export const crearServidor = async (data: { nombre: string; ip_direccion: string }): Promise<ServidorCreado> => {
  const response = await api.post<ServidorCreado>('/servidores/', data);
  return response.data;
};

/** Genera un token nuevo para el agente; el anterior deja de funcionar. */
export const regenerarToken = async (servidorId: string): Promise<string> => {
  const response = await api.post<{ token_auth: string }>(`/servidores/${servidorId}/regenerar-token`);
  return response.data.token_auth;
};

export const actualizarReglasAlerta = async (servidorId: string, reglas: ReglasAlerta): Promise<Mensaje> => {
  const response = await api.put<Mensaje>(`/servidores/${servidorId}/reglas-alerta`, reglas);
  return response.data;
};

/** Umbrales dinámicos: lo normal en la franja horaria actual y cuánto falta por aprender. */
export const getLineaBase = async (servidorId: string): Promise<LineaBase> => {
  const response = await api.get<LineaBase>(`/servidores/${servidorId}/linea-base`);
  return response.data;
};

/** Mantenimiento: las alertas se registran pero no se notifican. Con 0 minutos se quita. */
export const silenciarServidor = async (servidorId: string, minutos: number): Promise<Mensaje & { silenciado_hasta: string | null }> => {
  const response = await api.post<Mensaje & { silenciado_hasta: string | null }>(`/servidores/${servidorId}/silenciar`, { minutos });
  return response.data;
};

export const asignarUsuariosServidor = async (servidorId: string, usuariosIds: string[]): Promise<Mensaje> => {
  const response = await api.put<Mensaje>(`/servidores/${servidorId}/asignar-usuarios`, {
    usuario_ids: usuariosIds,
  });
  return response.data;
};

export const eliminarServidor = async (servidorId: string): Promise<Mensaje> => {
  const response = await api.delete<Mensaje>(`/servidores/${servidorId}`);
  return response.data;
};

export const renombrarServidor = async (servidorId: string, nombre: string): Promise<Mensaje> => {
  const response = await api.put<Mensaje>(`/servidores/${servidorId}`, { nombre });
  return response.data;
};

export type PeriodoInforme = '24h' | '7d' | '30d';

export const descargarReportePdf = (servidorId: string, periodo: PeriodoInforme) =>
  descargarFichero(`/servidores/${servidorId}/reporte-pdf`, { periodo }, `Informe_${periodo}.pdf`);

export const descargarInformeGeneral = (periodo: PeriodoInforme) =>
  descargarFichero('/servidores/reporte-pdf', { periodo }, `Informe_general_${periodo}.pdf`);
