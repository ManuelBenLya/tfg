"use client";

import type { Rango } from '@/services/tipos';

const OPCIONES: { valor: Rango; etiqueta: string; descripcion: string }[] = [
  { valor: '15m', etiqueta: '15m', descripcion: 'Últimos 15 minutos' },
  { valor: '1h', etiqueta: '1h', descripcion: 'Última hora' },
  { valor: '24h', etiqueta: '24h', descripcion: 'Últimas 24 horas' },
  { valor: '7d', etiqueta: '7d', descripcion: 'Últimos 7 días' },
];

/** Control segmentado para elegir el periodo de las gráficas. */
export default function SelectorRango({ valor, onChange }: { valor: Rango; onChange: (rango: Rango) => void }) {
  return (
    <div className="flex rounded border border-border bg-surface p-0.5" role="group" aria-label="Periodo">
      {OPCIONES.map((opcion) => (
        <button
          key={opcion.valor}
          onClick={() => onChange(opcion.valor)}
          aria-pressed={valor === opcion.valor}
          title={opcion.descripcion}
          className={`rounded-sm px-3 py-1.5 font-mono text-xs transition-colors ${
            valor === opcion.valor ? 'bg-raised font-medium text-title' : 'text-light hover:text-title'
          }`}
        >
          {opcion.etiqueta}
        </button>
      ))}
    </div>
  );
}
