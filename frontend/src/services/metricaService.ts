import api from './api';
import type { Metrica, Rango, SerieMetricas } from './tipos';

const paramsServidor = (servidorId?: string) =>
  servidorId && servidorId !== 'all' ? { servidor_id: servidorId } : {};

/** Serie ya agregada por el backend (medias por intervalo), lista para dibujar. */
export const getSerie = async (rango: Rango, servidorId?: string): Promise<SerieMetricas> => {
  const response = await api.get<SerieMetricas>('/metricas/serie', {
    params: { rango, ...paramsServidor(servidorId) },
  });
  return response.data;
};

/** Última lectura de cada servidor (o de uno concreto). */
export const getUltimas = async (servidorId?: string): Promise<Metrica[]> => {
  const response = await api.get<Metrica[]>('/metricas/ultimas', { params: paramsServidor(servidorId) });
  return response.data;
};
