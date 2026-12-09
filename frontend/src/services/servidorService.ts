import api from './api';
import type { Mensaje, Servidor } from './tipos';

export type { Servidor } from './tipos';

// Respuesta del alta: es el único momento en que la API devuelve el token en claro
export interface ServidorCreado extends Servidor {
  token_auth: string;
}

export interface UmbralesPayload {
  umbral_cpu: number;
  umbral_ram: number;
  umbral_disco: number;
  umbral_red: number;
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

export const actualizarUmbrales = async (servidorId: string, umbrales: UmbralesPayload): Promise<Mensaje> => {
  const response = await api.patch<Mensaje>(`/servidores/${servidorId}/umbrales`, umbrales);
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

export const descargarReportePdf = async (servidorId: string): Promise<Blob> => {
  const response = await api.get<Blob>(`/servidores/${servidorId}/reporte-pdf`, {
    responseType: 'blob',
  });
  return response.data;
};
