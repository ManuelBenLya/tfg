"use client";

import { KeyRound, X } from 'lucide-react';

import BloqueConfiguracionAgente from './BloqueConfiguracionAgente';

/** Muestra el token recién regenerado de un servidor. */
export default function ModalToken({ nombreServidor, token, onClose }: { nombreServidor: string; token: string; onClose: () => void }) {
  return (
    <div className="fixed inset-0 bg-black/50 backdrop-blur-sm flex items-center justify-center z-50 p-4">
      <div className="bg-surface rounded-xl shadow-xl w-full max-w-md border border-border overflow-hidden">
        <div className="px-6 py-4 border-b border-border flex items-center justify-between bg-body/50">
          <div className="flex items-center gap-2 text-title">
            <KeyRound size={20} className="text-main" />
            <h3 className="font-semibold">Nuevo token de {nombreServidor}</h3>
          </div>
          <button onClick={onClose} className="text-light hover:text-title transition-colors" aria-label="Cerrar">
            <X size={20} />
          </button>
        </div>
        <div className="p-6 space-y-5">
          <p className="text-sm text-text">
            El token anterior ha dejado de funcionar. Abre <strong>Configurar Agente</strong> en ese servidor y pega el nuevo.
          </p>
          <BloqueConfiguracionAgente token={token} />
          <button
            onClick={onClose}
            className="w-full py-2.5 text-sm font-medium text-white bg-main hover:bg-opacity-90 rounded-lg transition-colors"
          >
            Hecho
          </button>
        </div>
      </div>
    </div>
  );
}
