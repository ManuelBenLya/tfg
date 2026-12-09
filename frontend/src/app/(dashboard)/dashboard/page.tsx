"use client";

import { useState } from 'react';

import CpuChart from '@/components/charts/CpuChart';
import NetworkChart from '@/components/charts/NetworkChart';
import RamChart from '@/components/charts/RamChart';
import type { PuntoGrafica } from '@/components/charts/tipos';
import ListaNodos from '@/components/dashboard/ListaNodos';
import PanelDisco from '@/components/dashboard/PanelDisco';
import SelectorRango from '@/components/dashboard/SelectorRango';
import SelectorVista from '@/components/dashboard/SelectorVista';
import { useCarga } from '@/hooks/useCarga';
import { getAlertasPendientes } from '@/services/alertaService';
import { extraerMensajeError } from '@/services/api';
import { describirIntervalo, formatoEjeTiempo } from '@/services/formato';
import { getSerie, getUltimas } from '@/services/metricaService';
import { getServidores } from '@/services/servidorService';
import type { Rango } from '@/services/tipos';

const media = (valores: number[]) =>
  valores.length ? Number((valores.reduce((a, b) => a + b, 0) / valores.length).toFixed(1)) : null;

function Tarjeta({ titulo, valor, color = 'text-title' }: { titulo: string; valor: string; color?: string }) {
  return (
    <div className="bg-surface p-6 rounded-xl border border-border shadow-sm transition-colors duration-200">
      <h3 className="text-light font-medium">{titulo}</h3>
      <p className={`text-3xl font-bold mt-2 truncate ${color}`}>{valor}</p>
    </div>
  );
}

function SinDatos({ alto = 'h-64' }: { alto?: string }) {
  return (
    <div className={`flex ${alto} items-center justify-center text-light text-sm text-center px-4`}>
      Sin datos en este periodo. Comprueba que el agente está en marcha.
    </div>
  );
}

export default function DashboardPage() {
  const [rango, setRango] = useState<Rango>('1h');
  const [vistaElegida, setVistaElegida] = useState('all');

  const servidores = useCarga(getServidores, 'servidores', 10000);
  const listaServidores = servidores.datos ?? [];

  // Si el servidor elegido deja de existir (lo han borrado), se vuelve a la vista global
  const vista = vistaElegida === 'all' || !servidores.datos || listaServidores.some((s) => s.id === vistaElegida)
    ? vistaElegida
    : 'all';
  const servidorElegido = listaServidores.find((s) => s.id === vista);

  const serie = useCarga(() => getSerie(rango, vista), `serie|${rango}|${vista}`, rango === '15m' || rango === '1h' ? 10000 : 60000);
  const ultimas = useCarga(() => getUltimas(vista), `ultimas|${vista}`, 10000);
  const alertas = useCarga(getAlertasPendientes, 'alertas', 15000);

  const datosGraficas: PuntoGrafica[] = (serie.datos?.puntos ?? []).map((p) => ({
    time: formatoEjeTiempo(p.tiempo, rango),
    cpu: p.cpu_usage_pct,
    ram: p.ram_usage_pct,
    network: p.network_latency_ms,
  }));
  const hayDatos = datosGraficas.length > 0;
  const hayRam = datosGraficas.some((p) => p.ram !== null);

  // Valores actuales: última lectura de los servidores que siguen Online
  const online = new Set(listaServidores.filter((s) => s.estado === 'Online').map((s) => s.id));
  const lecturasActuales = (ultimas.datos ?? []).filter((m) => online.has(m.servidor_id));
  const cpuActual = media(lecturasActuales.map((m) => m.cpu_usage_pct));
  const ramActual = media(lecturasActuales.flatMap((m) => (m.ram_usage_pct === null ? [] : [m.ram_usage_pct])));

  const alertasVista = (alertas.datos ?? []).filter((a) => vista === 'all' || a.servidor_id === vista);
  const errorCarga = servidores.error || serie.error;

  return (
    <div className="space-y-6">
      <header className="flex flex-col xl:flex-row xl:items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold text-title">Resumen del Sistema</h1>
          <p className="text-text mt-2">Visión general de la infraestructura monitorizada.</p>
        </div>

        <div className="flex flex-col sm:flex-row items-center gap-3">
          <SelectorRango valor={rango} onChange={setRango} />
          <SelectorVista servidores={listaServidores} valor={vista} onChange={setVistaElegida} />
        </div>
      </header>

      {errorCarga ? (
        <div className="bg-red-500/10 border border-red-500/20 text-red-500 text-sm p-3 rounded-lg">
          {extraerMensajeError(errorCarga, 'No se pudieron cargar los datos del panel.')}
        </div>
      ) : null}

      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-6">
        {servidorElegido ? (
          <Tarjeta titulo="Dirección IP" valor={servidorElegido.ip_direccion} />
        ) : (
          <Tarjeta titulo="Servidores Online" valor={`${online.size} / ${listaServidores.length}`} />
        )}
        <Tarjeta titulo="Alertas Pendientes" valor={String(alertasVista.length)} color="text-red-500" />
        <Tarjeta titulo={`CPU ${servidorElegido ? '' : 'Media '}Actual`} valor={cpuActual === null ? '—' : `${cpuActual}%`} color="text-main" />
        <Tarjeta titulo={`RAM ${servidorElegido ? '' : 'Media '}Actual`} valor={ramActual === null ? '—' : `${ramActual}%`} color="text-emerald-500" />
      </div>

      <ListaNodos servidores={listaServidores} />

      <div className="bg-surface p-6 rounded-xl border border-border shadow-sm transition-colors duration-200">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div className="flex items-center gap-3">
            <h3 className="text-title font-semibold text-lg">Rendimiento de CPU</h3>
            <span className="text-xs font-medium bg-body text-light px-2.5 py-1 rounded-full border border-border">
              {servidorElegido?.nombre ?? 'Toda la Infraestructura'}
            </span>
          </div>
          {serie.datos && (
            <span className="text-xs text-light">Media cada {describirIntervalo(serie.datos.intervalo_segundos)}</span>
          )}
        </div>
        {hayDatos ? <CpuChart data={datosGraficas} /> : <SinDatos alto="h-72" />}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="bg-surface p-6 rounded-xl border border-border shadow-sm transition-colors duration-200">
          <h3 className="text-title font-semibold text-lg">Memoria RAM en uso (%)</h3>
          {hayRam ? <RamChart data={datosGraficas} /> : <SinDatos />}
        </div>

        <div className="bg-surface p-6 rounded-xl border border-border shadow-sm transition-colors duration-200">
          <h3 className="text-title font-semibold text-lg">Latencia de Red (ms)</h3>
          {hayDatos ? <NetworkChart data={datosGraficas} /> : <SinDatos />}
        </div>

        <PanelDisco metricas={ultimas.datos ?? []} servidores={listaServidores} conNombre={vista === 'all'} />
      </div>
    </div>
  );
}
