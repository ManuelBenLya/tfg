import api from './api';
import type { ServiciosServidor, ServicioVigilado } from './tipos';

/** Último informe de servicios del agente (para elegir cuáles vigilar) y los vigilados. */
export const getServiciosServidor = async (servidorId: string): Promise<ServiciosServidor> => {
  const response = await api.get<ServiciosServidor>(`/servidores/${servidorId}/servicios`);
  return response.data;
};

/** Sustituye la lista de servicios vigilados de un servidor (solo administradores). */
export const guardarVigilados = async (servidorId: string, nombres: string[]): Promise<ServiciosServidor> => {
  const response = await api.put<ServiciosServidor>(`/servidores/${servidorId}/servicios-vigilados`, { nombres });
  return response.data;
};

/** Servicios vigilados de todos los servidores visibles, o de uno; primero los que fallan. */
export const getVigilados = async (servidorId?: string): Promise<ServicioVigilado[]> => {
  const params = servidorId && servidorId !== 'all' ? { servidor_id: servidorId } : undefined;
  const response = await api.get<ServicioVigilado[]>('/servicios/vigilados', { params });
  return response.data;
};
