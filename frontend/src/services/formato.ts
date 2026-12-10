import type { DetalleServicio, Rango } from './tipos';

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

/** Duración en texto corto, como en las notificaciones: "menos de 1 min", "23 min", "2 h 5 min", "3 d 4 h". */
export const duracion = (desdeIso: string, hasta: number | string = Date.now()) => {
  const fin = typeof hasta === 'string' ? new Date(hasta).getTime() : hasta;
  let minutos = Math.max(0, Math.floor((fin - new Date(desdeIso).getTime()) / 60000));
  if (minutos < 1) return 'menos de 1 min';
  if (minutos < 60) return `${minutos} min`;
  let horas = Math.floor(minutos / 60);
  minutos %= 60;
  if (horas < 24) return minutos ? `${horas} h ${minutos} min` : `${horas} h`;
  const dias = Math.floor(horas / 24);
  horas %= 24;
  return horas ? `${dias} d ${horas} h` : `${dias} d`;
};

const SALUD: Record<string, string> = { unhealthy: 'no sano', starting: 'comprobando salud' };

/**
 * Resumen corto del detalle de un servicio para las tablas:
 * "2/3 en marcha · 4 reinicios", "200 en 85 ms", "salida 137 · sin memoria (OOMKilled)".
 */
export const resumenDetalle = (detalle: DetalleServicio | null | undefined): string => {
  if (!detalle) return '';
  const d = detalle;
  const partes: string[] = [];
  if (typeof d.error === 'string') partes.push(d.error);
  if (typeof d.codigo === 'number') {
    partes.push(typeof d.latencia_ms === 'number' ? `${d.codigo} en ${formatoNumero(d.latencia_ms, 0)} ms` : `HTTP ${d.codigo}`);
  }
  if (d.esperado != null) partes.push(`esperado ${d.esperado}`);
  if (typeof d.latencia_max_ms === 'number') partes.push(`máx. ${formatoNumero(d.latencia_max_ms, 0)} ms`);
  if (typeof d.listas === 'number' && typeof d.deseadas === 'number') partes.push(`${d.listas}/${d.deseadas} listas`);
  if (typeof d.en_marcha === 'number' && typeof d.total === 'number' && d.total > 1) partes.push(`${d.en_marcha}/${d.total} en marcha`);
  if (typeof d.reinicios === 'number' && d.reinicios > 0) partes.push(`${d.reinicios} ${d.reinicios === 1 ? 'reinicio' : 'reinicios'}`);
  if (typeof d.salud === 'string' && d.salud !== 'healthy') partes.push(SALUD[d.salud] ?? d.salud);
  if (typeof d.codigo_salida === 'number' && d.codigo_salida !== 0) partes.push(`salida ${d.codigo_salida}`);
  if (typeof d.motivo === 'string') partes.push(d.motivo);
  return partes.join(' · ');
};
