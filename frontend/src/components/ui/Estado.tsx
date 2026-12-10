import type { Arranque, EstadoServicio as TipoEstadoServicio, Origen } from '@/services/tipos';

type Tono = 'ok' | 'warn' | 'danger' | 'neutro';

const COLOR: Record<Tono, string> = {
  ok: 'text-ok',
  warn: 'text-warn',
  danger: 'text-danger',
  neutro: 'text-light',
};

/** Estado en monoespaciada con un símbolo delante: el color nunca es la única pista. */
function Indicador({ tono, simbolo, texto, fuerte = false }: { tono: Tono; simbolo: string; texto: string; fuerte?: boolean }) {
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap font-mono text-[11px] uppercase tracking-[0.04em] ${COLOR[tono]} ${fuerte ? 'font-bold' : 'font-medium'}`}>
      <span aria-hidden="true">{simbolo}</span>
      {texto}
    </span>
  );
}

export function EstadoServidor({ estado }: { estado: string }) {
  return estado?.toLowerCase() === 'online'
    ? <Indicador tono="ok" simbolo="●" texto="Online" />
    : <Indicador tono="neutro" simbolo="○" texto="Offline" />;
}

const SERVICIO: Record<TipoEstadoServicio, { tono: Tono; simbolo: string; texto: string; fuerte?: boolean }> = {
  activo: { tono: 'ok', simbolo: '●', texto: 'Activo' },
  degradado: { tono: 'warn', simbolo: '◒', texto: 'Degradado', fuerte: true },
  detenido: { tono: 'neutro', simbolo: '○', texto: 'Detenido' },
  fallido: { tono: 'danger', simbolo: '✕', texto: 'Fallido', fuerte: true },
  no_encontrado: { tono: 'danger', simbolo: '?', texto: 'No encontrado', fuerte: true },
  iniciando: { tono: 'warn', simbolo: '◐', texto: 'Iniciándose' },
  deteniendo: { tono: 'warn', simbolo: '◐', texto: 'Deteniéndose' },
  recargando: { tono: 'warn', simbolo: '◐', texto: 'Recargando' },
  pausado: { tono: 'warn', simbolo: '‖', texto: 'Pausado' },
};

/** Estados que generan alerta en un servicio vigilado ("degradado" es el leve). */
export const ESTADOS_PROBLEMA: TipoEstadoServicio[] = ['fallido', 'degradado', 'detenido', 'no_encontrado'];
export const ESTADOS_GRAVES: TipoEstadoServicio[] = ['fallido', 'detenido', 'no_encontrado'];

/**
 * En la lista general, "detenido" es normal (hay muchos servicios que no se usan) y va en gris.
 * En un servicio vigilado es un problema: con `vigilado` se resalta igual que un fallo.
 */
export function EstadoServicio({ estado, vigilado = false }: { estado: TipoEstadoServicio | null; vigilado?: boolean }) {
  if (!estado) return <Indicador tono="neutro" simbolo="–" texto="Sin datos" />;
  const indicador = SERVICIO[estado];
  return vigilado && ESTADOS_GRAVES.includes(estado)
    ? <Indicador {...indicador} tono="danger" fuerte />
    : <Indicador {...indicador} />;
}

export const NOMBRE_ORIGEN: Record<Origen, string> = {
  sistema: 'Sistema',
  docker: 'Docker',
  kubernetes: 'Kubernetes',
  http: 'HTTP',
};

const CORTO_ORIGEN: Record<Origen, string> = { sistema: 'SIS', docker: 'DOCKER', kubernetes: 'K8S', http: 'HTTP' };

/** Etiqueta pequeña con la procedencia del servicio. */
export function EtiquetaOrigen({ origen }: { origen: Origen }) {
  return (
    <span
      title={NOMBRE_ORIGEN[origen]}
      className="inline-block shrink-0 rounded-sm border border-border px-1 py-px font-mono text-[9.5px] font-semibold uppercase leading-[14px] tracking-[0.06em] text-light"
    >
      {CORTO_ORIGEN[origen]}
    </span>
  );
}

export const ETIQUETA_ARRANQUE: Record<Arranque, string> = {
  automatico: 'Automático',
  manual: 'Manual',
  deshabilitado: 'Deshabilitado',
};
