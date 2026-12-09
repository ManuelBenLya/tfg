"use client";

import { useState } from 'react';
import { ChevronDown, Layers, Server } from 'lucide-react';

import type { Servidor } from '@/services/tipos';

interface Props {
  servidores: Servidor[];
  valor: string; // 'all' o el id de un servidor
  onChange: (vista: string) => void;
}

export default function SelectorVista({ servidores, valor, onChange }: Props) {
  const [abierto, setAbierto] = useState(false);
  const opciones = [
    { id: 'all', nombre: 'Toda la Infraestructura', Icono: Layers },
    ...servidores.map((s) => ({ id: s.id, nombre: s.nombre, Icono: Server })),
  ];
  const actual = opciones.find((o) => o.id === valor) ?? opciones[0];

  return (
    <div className="relative w-full sm:w-auto">
      <button
        onClick={() => setAbierto(!abierto)}
        className="flex items-center gap-3 bg-surface border border-border px-4 py-2.5 rounded-lg shadow-sm hover:border-main transition-colors text-title min-w-[250px] justify-between w-full"
      >
        <div className="flex items-center gap-2">
          <actual.Icono size={18} className="text-main" />
          <span className="font-medium">{actual.nombre}</span>
        </div>
        <ChevronDown size={18} className={`text-light transition-transform ${abierto ? 'rotate-180' : ''}`} />
      </button>

      {abierto && (
        <div className="absolute right-0 top-full mt-2 w-full bg-surface border border-border rounded-lg shadow-lg overflow-hidden z-20 max-h-64 overflow-y-auto">
          {opciones.map(({ id, nombre, Icono }) => (
            <button
              key={id}
              onClick={() => {
                onChange(id);
                setAbierto(false);
              }}
              className={`w-full flex items-center gap-3 px-4 py-3 text-left transition-colors hover:bg-body ${
                actual.id === id ? 'bg-body text-main font-medium border-l-2 border-main' : 'text-text border-l-2 border-transparent'
              }`}
            >
              <Icono size={18} className={actual.id === id ? 'text-main' : 'text-light'} />
              {nombre}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
