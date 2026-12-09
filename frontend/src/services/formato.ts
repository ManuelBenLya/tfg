import type { Rango } from './tipos';

// La API devuelve las fechas en UTC con zona horaria ("+00:00"): el navegador las
// convierte a la hora local del usuario.

const OPCIONES_EJE: Record<Rango, Intl.DateTimeFormatOptions> = {
  '15m': { hour: '2-digit', minute: '2-digit', second: '2-digit' },
  '1h': { hour: '2-digit', minute: '2-digit' },
  '24h': { hour: '2-digit', minute: '2-digit' },
  '7d': { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' },
};

export const formatoEjeTiempo = (iso: string, rango: Rango) =>
  new Date(iso).toLocaleString('es-ES', OPCIONES_EJE[rango]);

export const formatoFechaHora = (iso: string) =>
  new Date(iso).toLocaleString('es-ES', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });

export const describirIntervalo = (segundos: number) =>
  segundos < 60 ? `${segundos} s` : segundos < 3600 ? `${segundos / 60} min` : `${segundos / 3600} h`;
