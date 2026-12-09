"use client";

import { Clock } from 'lucide-react';

import type { Rango } from '@/services/tipos';

const OPCIONES: { valor: Rango; etiqueta: string }[] = [
  { valor: '15m', etiqueta: '15 Min' },
  { valor: '1h', etiqueta: '1 Hora' },
  { valor: '24h', etiqueta: '24 Horas' },
  { valor: '7d', etiqueta: '7 Días' },
];

export default function SelectorRango({ valor, onChange }: { valor: Rango; onChange: (rango: Rango) => void }) {
  return (
    <div className="flex items-center bg-surface border border-border rounded-lg p-1 shadow-sm w-full sm:w-auto">
      <Clock size={16} className="text-light mx-2" />
      {OPCIONES.map((opcion) => (
        <button
          key={opcion.valor}
          onClick={() => onChange(opcion.valor)}
          className={`px-3 py-2 text-xs font-medium rounded-md transition-all flex-1 sm:flex-none ${
            valor === opcion.valor
              ? 'bg-body text-main shadow-sm border border-border'
              : 'text-light hover:text-title hover:bg-body/50'
          }`}
        >
          {opcion.etiqueta}
        </button>
      ))}
    </div>
  );
}
