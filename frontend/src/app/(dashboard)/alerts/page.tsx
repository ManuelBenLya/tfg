"use client";

import { useState } from 'react';
import { Check, Loader2 } from 'lucide-react';

import { CabeceraPagina } from '@/components/ui/Panel';
import { useCarga } from '@/hooks/useCarga';
import { avisarCambioAlertas, getAlertas, marcarAlertaLeida, type Alerta } from '@/services/alertaService';
import { extraerMensajeError } from '@/services/api';
import { formatoFechaHora } from '@/services/formato';

type Filtro = 'pendientes' | 'resueltas' | 'todas';

const FILTROS: { valor: Filtro; texto: string }[] = [
  { valor: 'pendientes', texto: 'Pendientes' },
  { valor: 'resueltas', texto: 'Resueltas' },
  { valor: 'todas', texto: 'Todas' },
];

// Las alertas de servicios vigilados empiezan así (backend: crud/servicio.py, PREFIJO_ALERTA)
const esDeServicio = (alerta: Alerta) => alerta.mensaje.startsWith('Servicio vigilado ');

function Kpi({ etiqueta, valor, tono }: { etiqueta: string; valor: number; tono: string }) {
  return (
    <div className="panel flex flex-col gap-2.5 p-4">
      <span className="etiqueta">{etiqueta}</span>
      <span className={`font-mono text-[30px] font-medium leading-none ${valor > 0 ? tono : 'text-title'}`}>{valor}</span>
    </div>
  );
}

export default function AlertsPage() {
  const [filtro, setFiltro] = useState<Filtro>('pendientes');
  const [resolviendo, setResolviendo] = useState<number | null>(null);
  const [errorAccion, setErrorAccion] = useState('');

  // Se piden también las resueltas para poder consultarlas sin cambiar de página
  const alertas = useCarga(() => getAlertas('todas', 200), 'alertas', 10000);
  const lista = alertas.datos ?? [];

  const handleResolver = async (id: number) => {
    setResolviendo(id);
    setErrorAccion('');
    try {
      await marcarAlertaLeida(id);
      alertas.recargar();
      avisarCambioAlertas();
    } catch (error) {
      setErrorAccion(extraerMensajeError(error, 'No se pudo marcar la alerta como resuelta.'));
    } finally {
      setResolviendo(null);
    }
  };

  const pendientes = lista.filter((a) => !a.leida);
  const filtradas = filtro === 'todas' ? lista : filtro === 'pendientes' ? pendientes : lista.filter((a) => a.leida);
  const cuenta: Record<Filtro, number> = { pendientes: pendientes.length, resueltas: lista.length - pendientes.length, todas: lista.length };

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-5">
      <CabeceraPagina
        ruta="Infraestructura / Alertas"
        titulo="Alertas"
        descripcion="Umbrales superados y servicios vigilados que fallan, se detienen o desaparecen."
      >
        <div className="flex rounded border border-border bg-surface p-0.5" role="group" aria-label="Filtrar alertas">
          {FILTROS.map(({ valor, texto }) => (
            <button
              key={valor}
              onClick={() => setFiltro(valor)}
              aria-pressed={filtro === valor}
              className={`rounded-sm px-3 py-1.5 text-xs transition-colors ${filtro === valor ? 'bg-raised font-medium text-title' : 'text-light hover:text-title'}`}
            >
              {texto} <span className="font-mono opacity-70">{cuenta[valor]}</span>
            </button>
          ))}
        </div>
      </CabeceraPagina>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Kpi etiqueta="Pendientes" valor={pendientes.length} tono="text-warn" />
        <Kpi etiqueta="Pendientes de servicios" valor={pendientes.filter(esDeServicio).length} tono="text-danger" />
        <Kpi etiqueta="Pendientes de umbrales" valor={pendientes.filter((a) => !esDeServicio(a)).length} tono="text-warn" />
      </div>

      {(errorAccion || alertas.error) ? (
        <div className="aviso-error">{errorAccion || extraerMensajeError(alertas.error, 'No se pudieron cargar las alertas.')}</div>
      ) : null}

      <div className="panel overflow-x-auto">
        <table className="tabla">
          <thead>
            <tr>
              <th scope="col" className="!pl-4">Estado</th>
              <th scope="col">Fecha</th>
              <th scope="col">Servidor</th>
              <th scope="col">Tipo</th>
              <th scope="col">Detalle</th>
              <th scope="col" className="!pr-4 text-right"><span className="sr-only">Acción</span></th>
            </tr>
          </thead>
          <tbody>
            {alertas.cargando ? (
              <tr><td colSpan={6} className="py-12 text-center text-light"><Loader2 className="mx-auto animate-spin text-main" /></td></tr>
            ) : filtradas.length === 0 ? (
              <tr>
                <td colSpan={6} className="py-12 text-center text-light">
                  {filtro === 'pendientes' ? 'No hay alertas pendientes. Todo en orden.' : 'No hay alertas en esta vista.'}
                </td>
              </tr>
            ) : (
              filtradas.map((alerta) => (
                <tr key={alerta.id} className={alerta.leida ? 'opacity-70' : undefined}>
                  <td className="!pl-4">
                    {alerta.leida ? (
                      <span className="font-mono text-[11px] uppercase tracking-[0.04em] text-ok">✓ Resuelta</span>
                    ) : (
                      <span className="font-mono text-[11px] font-bold uppercase tracking-[0.04em] text-warn">● Pendiente</span>
                    )}
                  </td>
                  <td className="whitespace-nowrap font-mono text-xs text-light">{formatoFechaHora(alerta.tiempo)}</td>
                  <td className="whitespace-nowrap">{alerta.servidor_nombre}</td>
                  <td>
                    <span className="rounded-sm border border-border px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-[0.06em] text-light">
                      {esDeServicio(alerta) ? 'Servicio' : 'Umbral'}
                    </span>
                  </td>
                  <td className={`min-w-[260px] ${alerta.leida ? 'text-light' : 'text-title'}`}>{alerta.mensaje}</td>
                  <td className="!pr-4 text-right">
                    {!alerta.leida && (
                      <button
                        onClick={() => handleResolver(alerta.id)}
                        disabled={resolviendo === alerta.id}
                        className="btn-secundario whitespace-nowrap px-2.5 py-1 text-xs"
                      >
                        {resolviendo === alerta.id ? <Loader2 size={13} className="animate-spin" /> : <Check size={13} />}
                        Resolver
                      </button>
                    )}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
