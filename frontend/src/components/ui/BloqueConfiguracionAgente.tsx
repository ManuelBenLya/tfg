"use client";

import { useState } from 'react';
import { AlertCircle, CheckCircle2, Copy } from 'lucide-react';

import { URL_METRICAS_AGENTE } from '@/config';

function CampoCopiable({ etiqueta, valor }: { etiqueta: string; valor: string }) {
  const [copiado, setCopiado] = useState(false);

  const copiar = async () => {
    try {
      await navigator.clipboard.writeText(valor);
      setCopiado(true);
      setTimeout(() => setCopiado(false), 2000);
    } catch {
      // Sin permiso de portapapeles: el texto sigue visible para copiarlo a mano
    }
  };

  return (
    <div className="text-left">
      <p className="text-xs font-medium text-light uppercase mb-1">{etiqueta}</p>
      <div className="bg-body border border-border p-3 rounded-lg relative">
        <p className="font-mono text-sm text-title break-all pr-9">{valor}</p>
        <button
          onClick={copiar}
          title={`Copiar ${etiqueta.toLowerCase()}`}
          className="absolute right-2 top-1/2 -translate-y-1/2 p-2 text-light hover:text-main rounded-md transition-colors"
        >
          {copiado ? <CheckCircle2 size={18} className="text-emerald-500" /> : <Copy size={18} />}
        </button>
      </div>
    </div>
  );
}

/** Datos que hay que pegar en "Configurar Agente": la URL completa de la API y el token. */
export default function BloqueConfiguracionAgente({ token }: { token: string }) {
  return (
    <div className="space-y-4">
      <CampoCopiable etiqueta="URL de la API" valor={URL_METRICAS_AGENTE} />
      <CampoCopiable etiqueta="Token de acceso" valor={token} />

      <div className="p-3 bg-amber-500/10 border border-amber-500/30 rounded-lg text-left flex gap-3">
        <AlertCircle size={20} className="text-amber-500 shrink-0 mt-0.5" />
        <p className="text-xs text-amber-600 dark:text-amber-400">
          <strong>Importante:</strong> guarda el token ahora; por seguridad no se volverá a mostrar.
          Si lo pierdes, podrás generar uno nuevo desde el inventario de servidores.
        </p>
      </div>
    </div>
  );
}
