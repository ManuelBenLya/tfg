"use client";

import { useState } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';

import DiskChart, { type SectorDisco } from '@/components/charts/DiskChart';
import Panel, { SinDatos } from '@/components/ui/Panel';
import { formatoNumero } from '@/services/formato';
import type { Disco, Metrica, Servidor } from '@/services/tipos';

interface DiscoEtiquetado {
  clave: string;
  etiqueta: string;
  disco: Disco;
}

const redondear = (valor: number) => Number(valor.toFixed(2));

/** Reparte el espacio usado entre SO, BD, logs y "otros" a partir del % de uso y el espacio libre. */
function desglose(disco: Disco): SectorDisco[] {
  const pct = disco.usage_pct || 0;
  const libre = Number(disco.free_gb || 0);
  const so = Number(disco.os_gb || 0);
  const bd = Number(disco.db_gb || 0);
  const logs = Number(disco.logs_gb || 0);

  let otros = 0;
  if (pct > 0 && pct < 100) {
    const total = libre / ((100 - pct) / 100);
    otros = Math.max(0, total - libre - (so + bd + logs));
  }

  return [
    { name: 'Sistema operativo', value: redondear(so) },
    { name: 'Bases de datos', value: redondear(bd) },
    { name: 'Registros (logs)', value: redondear(logs) },
    { name: 'Otros archivos', value: redondear(otros) },
    { name: 'Libre', value: redondear(libre) },
  ];
}

/** Lista de discos de las últimas lecturas; con varios servidores se antepone su nombre. */
function discosDe(metricas: Metrica[], servidores: Servidor[], conNombre: boolean): DiscoEtiquetado[] {
  const nombres = new Map(servidores.map((s) => [s.id, s.nombre]));
  return [...metricas]
    .sort((a, b) => (nombres.get(a.servidor_id) ?? '').localeCompare(nombres.get(b.servidor_id) ?? ''))
    .flatMap((m) => {
      const discos: Disco[] = m.discos_json?.length
        ? m.discos_json
        : [{
            device: 'Principal',
            usage_pct: m.disk_usage_pct,
            free_gb: m.disk_free_gb ?? 0,
            os_gb: m.disk_os_gb ?? 0,
            db_gb: m.disk_db_gb ?? 0,
            logs_gb: m.disk_logs_gb ?? 0,
          }];
      const nombre = nombres.get(m.servidor_id) ?? 'Servidor';
      return discos.map((disco) => ({
        clave: `${m.servidor_id}-${disco.device}`,
        etiqueta: conNombre ? `${nombre} · ${disco.device}` : disco.device,
        disco,
      }));
    });
}

export default function PanelDisco({ metricas, servidores, conNombre }: { metricas: Metrica[]; servidores: Servidor[]; conNombre: boolean }) {
  const [indice, setIndice] = useState(0);
  const discos = discosDe(metricas, servidores, conNombre);
  const posicion = indice < discos.length ? indice : 0;
  const actual = discos[posicion];

  const navegacion = discos.length > 1 && (
    <div className="flex items-center gap-1">
      <button onClick={() => setIndice((i) => (i - 1 + discos.length) % discos.length)} className="btn-icono p-1" aria-label="Disco anterior">
        <ChevronLeft size={16} />
      </button>
      <span className="font-mono text-xs text-light">{posicion + 1}/{discos.length}</span>
      <button onClick={() => setIndice((i) => (i + 1) % discos.length)} className="btn-icono p-1" aria-label="Disco siguiente">
        <ChevronRight size={16} />
      </button>
    </div>
  );

  return (
    <Panel titulo="Disco" extra={navegacion}>
      {actual ? (
        <div className="flex flex-col gap-4">
          <div className="flex flex-col gap-1">
            <span className="truncate font-mono text-xs text-main" title={actual.etiqueta}>{actual.etiqueta}</span>
            <div className="flex items-baseline gap-3">
              <span className="font-mono text-[28px] font-medium leading-none text-title">
                {formatoNumero(actual.disco.usage_pct)}<span className="ml-1 text-sm text-light">%</span>
              </span>
              <span className="font-mono text-xs text-light">{formatoNumero(actual.disco.free_gb)} GB libres</span>
            </div>
          </div>
          <DiskChart data={desglose(actual.disco)} />
        </div>
      ) : (
        <SinDatos>Esperando la primera lectura del agente.</SinDatos>
      )}
    </Panel>
  );
}
