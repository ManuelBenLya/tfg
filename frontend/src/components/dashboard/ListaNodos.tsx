import Panel, { SinDatos } from '@/components/ui/Panel';
import { EstadoServidor } from '@/components/ui/Estado';
import type { Servidor } from '@/services/tipos';

/** Servidores con su estado; al pulsar uno se muestra solo ese en el panel. */
export default function ListaNodos({
  servidores,
  vista,
  onElegir,
}: {
  servidores: Servidor[];
  vista: string;
  onElegir: (id: string) => void;
}) {
  const online = servidores.filter((s) => s.estado === 'Online').length;

  return (
    <Panel titulo="Nodos" extra={<span className="font-mono text-xs text-light">{online}/{servidores.length} online</span>}>
      {servidores.length === 0 ? (
        <SinDatos alto="h-40">Aún no hay servidores. Añade uno en Servidores e instala el agente en él.</SinDatos>
      ) : (
        <ul className="-mx-2 flex max-h-72 flex-col overflow-y-auto">
          {servidores.map((srv) => {
            const elegido = vista === srv.id;
            return (
              <li key={srv.id}>
                <button
                  onClick={() => onElegir(elegido ? 'all' : srv.id)}
                  aria-pressed={elegido}
                  title={elegido ? 'Ver toda la infraestructura' : `Ver solo ${srv.nombre}`}
                  className={`flex w-full items-center justify-between gap-3 rounded px-2 py-2.5 text-left transition-colors ${
                    elegido ? 'bg-raised' : 'hover:bg-raised/50'
                  }`}
                >
                  <span className="flex min-w-0 flex-col">
                    <span className={`truncate text-sm ${elegido ? 'font-medium text-title' : 'text-text'}`}>{srv.nombre}</span>
                    <span className="truncate font-mono text-[11px] text-light">{srv.ip_direccion}</span>
                  </span>
                  <EstadoServidor estado={srv.estado} />
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </Panel>
  );
}
