import api from './api';
import type { Alerta } from './tipos';

export type { Alerta } from './tipos';

export type EstadoAlerta = 'todas' | 'pendientes' | 'resueltas';

export const getAlertas = async (estado: EstadoAlerta = 'todas', limite = 200): Promise<Alerta[]> => {
  const response = await api.get<Alerta[]>('/alertas/', { params: { estado, limite } });
  return response.data;
};

export const getAlertasPendientes = async (): Promise<Alerta[]> => {
  const response = await api.get<Alerta[]>('/alertas/pendientes');
  return response.data;
};

export const marcarAlertaLeida = async (alertaId: number): Promise<void> => {
  await api.patch(`/alertas/${alertaId}/marcar-leida`);
};

// La barra lateral muestra el número de alertas pendientes: cuando una página las cambia,
// se lo comunica con este evento para que se actualice sin esperar al siguiente refresco.
export const EVENTO_ALERTAS = 'smi:alertas-cambiadas';
export const avisarCambioAlertas = () => window.dispatchEvent(new Event(EVENTO_ALERTAS));
