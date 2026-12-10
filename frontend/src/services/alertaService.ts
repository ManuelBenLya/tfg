import api from './api';
import type { Alerta } from './tipos';

export type { Alerta } from './tipos';

export type EstadoAlerta = 'activas' | 'resueltas' | 'todas';

export const getAlertas = async (estado: EstadoAlerta = 'todas', limite = 200): Promise<Alerta[]> => {
  const response = await api.get<Alerta[]>('/alertas/', { params: { estado, limite } });
  return response.data;
};

/** Alertas activas de los servidores visibles (las críticas primero). */
export const getAlertasActivas = async (): Promise<Alerta[]> => {
  const response = await api.get<Alerta[]>('/alertas/pendientes');
  return response.data;
};

/** "Lo estoy mirando": queda constancia de quién la ha visto; sigue activa. */
export const reconocerAlerta = async (alertaId: number): Promise<Alerta> => {
  const response = await api.patch<Alerta>(`/alertas/${alertaId}/reconocer`);
  return response.data;
};

/** La da por resuelta a mano. Si el problema sigue, se volverá a abrir. */
export const resolverAlerta = async (alertaId: number): Promise<Alerta> => {
  const response = await api.patch<Alerta>(`/alertas/${alertaId}/resolver`);
  return response.data;
};

// La barra lateral muestra el número de alertas activas: cuando una página las cambia,
// se lo comunica con este evento para que se actualice sin esperar al siguiente refresco.
export const EVENTO_ALERTAS = 'smi:alertas-cambiadas';
export const avisarCambioAlertas = () => window.dispatchEvent(new Event(EVENTO_ALERTAS));
