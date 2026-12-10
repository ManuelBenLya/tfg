import Link from 'next/link';

import Panel, { SinDatos } from '@/components/ui/Panel';
import { ESTADOS_PROBLEMA, ETIQUETA_ARRANQUE, EstadoServicio } from '@/components/ui/Estado';
import { haceTiempo } from '@/services/formato';
import type { ServicioVigilado } from '@/services/tipos';

// El agente envía la lista cada minuto: pasados 3 sin noticias, el estado puede estar desfasado
const MS_DATOS_ANTIGUOS = 3 * 60 * 1000;

const prioridad = (servicio: ServicioVigilado) =>
  servicio.estado && ESTADOS_PROBLEMA.includes(servicio.estado) ? 0 : servicio.estado === 'activo' ? 2 : 1;

interface Props {
  servicios: ServicioVigilado[] | undefined;
  conServidor: boolean;
  esAdmin: boolean;
  ahora: number;
}

/** Servicios vigilados con su estado: primero los que fallan o están parados. */
export default function PanelServicios({ servicios, conServidor, esAdmin, ahora }: Props) {
  const lista = [...(servicios ?? [])].sort(
    (a, b) => prioridad(a) - prioridad(b) || a.servidor_nombre.localeCompare(b.servidor_nombre) || a.nombre.localeCompare(b.nombre),
  );
  const conProblemas = lista.filter((s) => prioridad(s) === 0).length;

  const resumen = lista.length > 0 && (
    <span className="font-mono text-xs text-light">
      {lista.length - conProblemas} ok
      {conProblemas > 0 && <span className="font-bold text-danger"> · {conProblemas} con problemas</span>}
    </span>
  );

  return (
    <Panel titulo="Servicios vigilados" extra={resumen}>
      {servicios === undefined ? (
        <SinDatos alto="h-24">Cargando servicios...</SinDatos>
      ) : lista.length === 0 ? (
        <SinDatos alto="h-24">
          {esAdmin ? (
            <span>
              No vigilas ningún servicio. Elige cuáles en <Link href="/servers" className="text-main hover:underline">Servidores</Link>{' '}
              y recibirás una alerta si alguno falla, se detiene o desaparece.
            </span>
          ) : (
            'No hay servicios vigilados en tus servidores. Un administrador puede elegirlos en Servidores.'
          )}
        </SinDatos>
      ) : (
        <div className="-mx-4 -mb-4 overflow-x-auto">
          <table className="tabla">
            <thead>
              <tr>
                <th scope="col" className="!pl-4">Servicio</th>
                {conServidor && <th scope="col">Servidor</th>}
                <th scope="col">Estado</th>
                <th scope="col">Arranque</th>
                <th scope="col">Desde</th>
                <th scope="col" className="!pr-4">Informado</th>
              </tr>
            </thead>
            <tbody>
              {lista.map((servicio) => {
                const antiguo = !servicio.actualizado || ahora - new Date(servicio.actualizado).getTime() > MS_DATOS_ANTIGUOS;
                const problema = prioridad(servicio) === 0;
                return (
                  <tr key={servicio.id}>
                    <th scope="row" className="!pl-4">
                      <span className={`block font-mono text-[13px] ${problema ? 'font-medium text-danger' : 'text-title'}`}>{servicio.nombre}</span>
                      {servicio.descripcion && <span className="block max-w-[320px] truncate text-xs text-light" title={servicio.descripcion}>{servicio.descripcion}</span>}
                    </th>
                    {conServidor && <td className="whitespace-nowrap">{servicio.servidor_nombre}</td>}
                    <td><EstadoServicio estado={servicio.estado} vigilado /></td>
                    <td className="whitespace-nowrap text-light">{servicio.arranque ? ETIQUETA_ARRANQUE[servicio.arranque] : '—'}</td>
                    <td className="whitespace-nowrap font-mono text-xs text-light">
                      {servicio.cambio_estado ? haceTiempo(servicio.cambio_estado, ahora) : '—'}
                    </td>
                    <td className={`!pr-4 whitespace-nowrap font-mono text-xs ${antiguo ? 'text-warn' : 'text-light'}`}>
                      {servicio.actualizado
                        ? <span title={antiguo ? 'El agente no ha enviado la lista de servicios en los últimos minutos: el estado puede no ser el actual' : undefined}>
                            {antiguo && '⚠ '}{haceTiempo(servicio.actualizado, ahora)}
                          </span>
                        : 'esperando al agente'}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}
