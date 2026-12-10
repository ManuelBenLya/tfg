/** Un punto de las gráficas de líneas. null = sin dato en ese intervalo (se dibuja un hueco). */
export interface PuntoGrafica {
  time: string;
  cpu: number | null;
  ram: number | null;
  network: number | null;
  // Banda de lo normal para la hora [mínimo, límite] (umbrales dinámicos); null si no hay
  bandaCpu: [number, number] | null;
  bandaRam: [number, number] | null;
  bandaRed: [number, number] | null;
}

/** Límite crítico del servidor elegido, para dibujarlo como línea; sin servidor, no hay. */
export interface PropsGrafica {
  data: PuntoGrafica[];
  critico?: number | null;
}

export function banda(min: number | null, max: number | null): [number, number] | null {
  return min === null || max === null ? null : [min, max];
}

/** Texto del tooltip: el valor medido o, para la banda, su rango. */
export function formatoValor(valor: unknown, unidad: string): string {
  if (Array.isArray(valor)) return `${valor[0]}–${valor[1]} ${unidad}`;
  return `${valor} ${unidad}`;
}

// Colores del tema (variables CSS de globals.css): cambian solos al pasar de oscuro a claro
export const COLOR = {
  main: 'rgb(var(--c-main))',
  borde: 'rgb(var(--c-border))',
  tenue: 'rgb(var(--c-light))',
  ok: 'rgb(var(--c-ok))',
  peligro: 'rgb(var(--c-danger))',
};

export const NOMBRE_BANDA = 'Lo normal a esta hora';

export const estiloTooltip = {
  backgroundColor: 'rgb(var(--c-surface))',
  border: '1px solid rgb(var(--c-border))',
  borderRadius: 4,
  color: 'rgb(var(--c-text))',
  fontFamily: 'var(--font-mono)',
  fontSize: 12,
};

export const estiloEtiquetaTooltip = { color: 'rgb(var(--c-light))', marginBottom: 2 };

export const ejeTick = { fill: 'rgb(var(--c-light))', fontSize: 11, fontFamily: 'var(--font-mono)' };
