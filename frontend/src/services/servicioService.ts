import api from './api';
import type { ComprobacionHttp, DatosComprobacion, ServiciosServidor, ServicioRef, ServicioVigilado } from './tipos';

/** Último informe de servicios del agente (para elegir cuáles vigilar) y los vigilados. */
export const getServiciosServidor = async (servidorId: string): Promise<ServiciosServidor> => {
  const response = await api.get<ServiciosServidor>(`/servidores/${servidorId}/servicios`);
  return response.data;
};

/**
 * Sustituye la lista de servicios vigilados del sistema, Docker y Kubernetes de un servidor
 * (solo administradores). Las comprobaciones HTTP se vigilan siempre y no se tocan.
 */
export const guardarVigilados = async (servidorId: string, servicios: ServicioRef[]): Promise<ServiciosServidor> => {
  const response = await api.put<ServiciosServidor>(`/servidores/${servidorId}/servicios-vigilados`, { servicios });
  return response.data;
};

/** Servicios vigilados de todos los servidores visibles, o de uno; primero los que fallan. */
export const getVigilados = async (servidorId?: string): Promise<ServicioVigilado[]> => {
  const params = servidorId && servidorId !== 'all' ? { servidor_id: servidorId } : undefined;
  const response = await api.get<ServicioVigilado[]>('/servicios/vigilados', { params });
  return response.data;
};

// Comprobaciones HTTP (las ejecuta el agente desde el propio servidor cada minuto)

export const getComprobaciones = async (servidorId: string): Promise<ComprobacionHttp[]> => {
  const response = await api.get<ComprobacionHttp[]>(`/servidores/${servidorId}/comprobaciones`);
  return response.data;
};

export const crearComprobacion = async (servidorId: string, datos: DatosComprobacion): Promise<ComprobacionHttp> => {
  const response = await api.post<ComprobacionHttp>(`/servidores/${servidorId}/comprobaciones`, datos);
  return response.data;
};

export const actualizarComprobacion = async (
  servidorId: string, id: number, datos: DatosComprobacion,
): Promise<ComprobacionHttp> => {
  const response = await api.put<ComprobacionHttp>(`/servidores/${servidorId}/comprobaciones/${id}`, datos);
  return response.data;
};

export const borrarComprobacion = async (servidorId: string, id: number): Promise<void> => {
  await api.delete(`/servidores/${servidorId}/comprobaciones/${id}`);
};
