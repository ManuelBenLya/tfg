/** Un punto de las gráficas de líneas. null = sin dato en ese intervalo (se dibuja un hueco). */
export interface PuntoGrafica {
  time: string;
  cpu: number | null;
  ram: number | null;
  network: number | null;
}

// Estilo común de los tooltips, con las variables CSS del tema (claro/oscuro)
export const estiloTooltip = {
  backgroundColor: 'var(--surface-color)',
  borderColor: 'var(--border-color)',
  color: 'var(--text-color)',
  borderRadius: '8px',
};
