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

/** Número con coma decimal, como se escribe en español: 27,9 */
export const formatoNumero = (valor: number, decimales = 1) =>
  valor.toLocaleString('es-ES', { minimumFractionDigits: 0, maximumFractionDigits: decimales });

/** Tiempo transcurrido en texto corto: "hace 12 s", "hace 4 min", "hace 3 h", "hace 2 d". */
export const haceTiempo = (iso: string, ahora = Date.now()) => {
  const segundos = Math.max(0, Math.round((ahora - new Date(iso).getTime()) / 1000));
  if (segundos < 60) return `hace ${segundos} s`;
  if (segundos < 3600) return `hace ${Math.floor(segundos / 60)} min`;
  if (segundos < 86400) return `hace ${Math.floor(segundos / 3600)} h`;
  return `hace ${Math.floor(segundos / 86400)} d`;
};
