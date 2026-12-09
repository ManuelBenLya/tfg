"use client";

import { useState } from 'react';
import { AlertTriangle, Bell, CheckCircle, Clock, Server, XCircle } from 'lucide-react';

import { useCarga } from '@/hooks/useCarga';
import { getAlertas, marcarAlertaLeida } from '@/services/alertaService';
import { extraerMensajeError } from '@/services/api';
import { formatoFechaHora } from '@/services/formato';

type Filtro = 'all' | 'active' | 'resolved';

const FILTROS: { valor: Filtro; texto: string }[] = [
  { valor: 'all', texto: 'Todas' },
  { valor: 'active', texto: 'Activas' },
  { valor: 'resolved', texto: 'Resueltas' },
];

export default function AlertsPage() {
  const [filtro, setFiltro] = useState<Filtro>('all');
  const [resolviendo, setResolviendo] = useState<number | null>(null);
  const [errorAccion, setErrorAccion] = useState('');

  // Se piden también las resueltas: antes solo se pedían las pendientes y una alerta
  // marcada como resuelta desaparecía de la lista a los pocos segundos
  const alertas = useCarga(() => getAlertas('todas', 200), 'alertas', 10000);
  const lista = alertas.datos ?? [];

  const handleResolver = async (id: number) => {
    setResolviendo(id);
    setErrorAccion('');
    try {
      await marcarAlertaLeida(id);
      alertas.recargar();
    } catch (error) {
      setErrorAccion(extraerMensajeError(error, 'No se pudo marcar la alerta como resuelta.'));
    } finally {
      setResolviendo(null);
    }
  };

  const filtradas = lista.filter((alerta) => {
    if (filtro === 'active') return !alerta.leida;
    if (filtro === 'resolved') return alerta.leida;
    return true;
  });

  const activas = lista.filter((a) => !a.leida).length;
  const resueltas = lista.length - activas;

  return (
    <div className="space-y-6">
      <header className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold text-title">Centro de Alertas</h1>
          <p className="text-text mt-1">Incidencias detectadas al superar los umbrales configurados en cada servidor.</p>
        </div>

        <div className="flex items-center gap-2 bg-surface border border-border p-1 rounded-lg">
          {FILTROS.map(({ valor, texto }) => (
            <button
              key={valor}
              onClick={() => setFiltro(valor)}
              className={`px-3 py-1.5 rounded-md text-xs font-medium transition-colors ${filtro === valor ? 'bg-main text-white' : 'text-text hover:text-title'}`}
            >
              {texto}
            </button>
          ))}
        </div>
      </header>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="bg-surface p-6 rounded-xl border border-border shadow-sm">
          <div className="flex items-center justify-between">
            <h3 className="text-light font-medium text-sm">Alertas Activas</h3>
            <span className="p-2 bg-red-500/10 text-red-500 rounded-lg"><XCircle size={18} /></span>
          </div>
          <p className="text-3xl font-bold text-red-500 mt-2">{activas}</p>
        </div>

        <div className="bg-surface p-6 rounded-xl border border-border shadow-sm">
          <div className="flex items-center justify-between">
            <h3 className="text-light font-medium text-sm">Motor de Detección</h3>
            <span className="p-2 bg-blue-500/10 text-main rounded-lg"><Bell size={18} /></span>
          </div>
          <p className="text-xl font-bold text-title mt-2">Umbrales por servidor</p>
        </div>

        <div className="bg-surface p-6 rounded-xl border border-border shadow-sm">
          <div className="flex items-center justify-between">
            <h3 className="text-light font-medium text-sm">Resueltas</h3>
            <span className="p-2 bg-emerald-500/10 text-emerald-500 rounded-lg"><CheckCircle size={18} /></span>
          </div>
          <p className="text-3xl font-bold text-emerald-500 mt-2">{resueltas}</p>
        </div>
      </div>

      {(errorAccion || alertas.error) ? (
        <div className="bg-red-500/10 border border-red-500/20 text-red-500 text-sm p-3 rounded-lg">
          {errorAccion || extraerMensajeError(alertas.error, 'No se pudieron cargar las alertas.')}
        </div>
      ) : null}

      <div className="bg-surface rounded-xl border border-border shadow-sm overflow-hidden divide-y divide-border">
        {alertas.cargando ? (
          <div className="p-12 text-center text-light">Cargando alertas del sistema...</div>
        ) : filtradas.length === 0 ? (
          <div className="p-12 text-center text-light">
            No hay alertas que coincidan con este filtro. ¡El sistema está estable!
          </div>
        ) : (
          filtradas.map((alerta) => (
            <div key={alerta.id} className="p-5 flex flex-col md:flex-row md:items-center justify-between gap-4 hover:bg-body/30 transition-colors">
              <div className="flex items-start gap-4">
                <div className="mt-1">
                  {!alerta.leida ? (
                    <span className="p-2.5 bg-red-500/10 text-red-500 rounded-xl inline-block border border-red-500/20"><AlertTriangle size={20} /></span>
                  ) : (
                    <span className="p-2.5 bg-emerald-500/10 text-emerald-500 rounded-xl inline-block border border-emerald-500/20"><CheckCircle size={20} /></span>
                  )}
                </div>
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-mono bg-body border border-border px-2 py-0.5 rounded text-light">ALT-{alerta.id}</span>
                    <span className="text-xs font-medium text-main flex items-center gap-1"><Server size={12} /> {alerta.servidor_nombre}</span>
                    <span className="text-xs text-light flex items-center gap-1"><Clock size={12} /> {formatoFechaHora(alerta.tiempo)}</span>
                  </div>
                  <p className="text-title font-medium mt-1.5">{alerta.mensaje}</p>
                </div>
              </div>

              <div className="flex items-center gap-3 self-end md:self-center">
                {!alerta.leida ? (
                  <button
                    onClick={() => handleResolver(alerta.id)}
                    disabled={resolviendo === alerta.id}
                    className="bg-body hover:bg-border text-title border border-border px-3.5 py-1.5 rounded-lg text-xs font-medium transition-colors shadow-sm cursor-pointer disabled:opacity-50"
                  >
                    {resolviendo === alerta.id ? 'Guardando...' : 'Marcar como Resuelta'}
                  </button>
                ) : (
                  <span className="inline-flex items-center gap-1.5 text-emerald-500 bg-emerald-500/10 px-3 py-1.5 rounded-lg text-xs font-medium">
                    <CheckCircle size={14} /> Resuelta
                  </span>
                )}
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
