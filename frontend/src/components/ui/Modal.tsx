"use client";

import { useEffect } from 'react';
import { X } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';

/** Ventana modal común: fondo oscurecido, cabecera con título y cierre con Escape. */
export default function Modal({
  titulo,
  icono: Icono,
  onClose,
  children,
  ancho = 'max-w-md',
}: {
  titulo: string;
  icono?: LucideIcon;
  onClose: () => void;
  children: React.ReactNode;
  ancho?: string;
}) {
  useEffect(() => {
    const alPulsar = (evento: KeyboardEvent) => {
      if (evento.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', alPulsar);
    return () => window.removeEventListener('keydown', alPulsar);
  }, [onClose]);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-[2px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="titulo-modal"
    >
      <div className={`panel flex max-h-[90vh] w-full flex-col shadow-2xl ${ancho}`}>
        <div className="flex items-center justify-between gap-3 border-b border-border px-5 py-3">
          <h2 id="titulo-modal" className="flex min-w-0 items-center gap-2 font-mono text-[13px] font-medium uppercase tracking-[0.06em] text-title">
            {Icono && <Icono size={16} className="shrink-0 text-main" aria-hidden="true" />}
            <span className="truncate">{titulo}</span>
          </h2>
          <button onClick={onClose} className="btn-icono" aria-label="Cerrar">
            <X size={18} />
          </button>
        </div>
        <div className="overflow-y-auto p-5">{children}</div>
      </div>
    </div>
  );
}
