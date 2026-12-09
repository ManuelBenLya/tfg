import { Server } from 'lucide-react';

import EstadoServidor from '@/components/ui/EstadoServidor';
import type { Servidor } from '@/services/tipos';

export default function ListaNodos({ servidores }: { servidores: Servidor[] }) {
  return (
    <div className="bg-surface p-6 rounded-xl border border-border shadow-sm transition-colors duration-200">
      <h3 className="text-title font-semibold text-lg mb-4">Nodos Conectados</h3>
      {servidores.length === 0 ? (
        <p className="text-light text-sm">
          No hay servidores registrados. Añade uno desde la sección Servidores e instala el agente en él.
        </p>
      ) : (
        <ul className="divide-y divide-border">
          {servidores.map((srv) => (
            <li key={srv.id} className="py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-body rounded-lg">
                  <Server size={18} className="text-main" />
                </div>
                <p className="font-medium text-title">{srv.nombre}</p>
              </div>
              <div className="flex items-center gap-2">
                <span className="text-xs font-mono bg-body text-text px-2 py-1 rounded border border-border">
                  IP: {srv.ip_direccion}
                </span>
                <EstadoServidor estado={srv.estado} />
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
