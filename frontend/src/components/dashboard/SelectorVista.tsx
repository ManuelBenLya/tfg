"use client";

import type { Servidor } from '@/services/tipos';

interface Props {
  servidores: Servidor[];
  valor: string; // 'all' o el id de un servidor
  onChange: (vista: string) => void;
}

/** Elige entre toda la infraestructura o un servidor concreto. */
export default function SelectorVista({ servidores, valor, onChange }: Props) {
  return (
    <label className="flex items-center gap-2">
      <span className="sr-only">Servidor</span>
      <select
        value={valor}
        onChange={(evento) => onChange(evento.target.value)}
        className="input w-auto min-w-[220px] cursor-pointer bg-surface py-[7px] font-mono text-[13px]"
      >
        <option value="all">Toda la infraestructura</option>
        {servidores.map((servidor) => (
          <option key={servidor.id} value={servidor.id}>{servidor.nombre}</option>
        ))}
      </select>
    </label>
  );
}
