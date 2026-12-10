/** Un punto de las gráficas de líneas. null = sin dato en ese intervalo (se dibuja un hueco). */
export interface PuntoGrafica {
  time: string;
  cpu: number | null;
  ram: number | null;
  network: number | null;
}

// Colores del tema (variables CSS de globals.css): cambian solos al pasar de oscuro a claro
export const COLOR = {
  main: 'rgb(var(--c-main))',
  borde: 'rgb(var(--c-border))',
  tenue: 'rgb(var(--c-light))',
};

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
