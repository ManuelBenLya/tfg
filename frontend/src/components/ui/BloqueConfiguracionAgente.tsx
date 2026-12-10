"use client";

import { useState } from 'react';
import { Check, Copy } from 'lucide-react';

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
    <div className="flex flex-col gap-1.5 text-left">
      <span className="etiqueta">{etiqueta}</span>
      <div className="flex items-start gap-2 rounded border border-border bg-body py-2 pl-3 pr-1.5">
        <code className="min-w-0 flex-1 break-all py-0.5 font-mono text-[13px] text-title">{valor}</code>
        <button onClick={copiar} title={`Copiar ${etiqueta.toLowerCase()}`} className="btn-icono p-1.5" aria-label={`Copiar ${etiqueta.toLowerCase()}`}>
          {copiado ? <Check size={16} className="text-ok" /> : <Copy size={16} />}
        </button>
      </div>
    </div>
  );
}

/** Datos que hay que pegar en "Configurar Agente": la URL completa de la API y el token. */
export default function BloqueConfiguracionAgente({ token }: { token: string }) {
  return (
    <div className="flex flex-col gap-4">
      <CampoCopiable etiqueta="URL de la API" valor={URL_METRICAS_AGENTE} />
      <CampoCopiable etiqueta="Token de acceso" valor={token} />
      <p className="aviso-warn text-left text-xs leading-relaxed">
        <strong>Guarda el token ahora:</strong> por seguridad no se volverá a mostrar.
        Si lo pierdes, genera uno nuevo desde el inventario de servidores.
      </p>
    </div>
  );
}
