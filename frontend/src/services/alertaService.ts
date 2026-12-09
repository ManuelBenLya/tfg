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
