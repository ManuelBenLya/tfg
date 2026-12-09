"use client";

import { useState } from 'react';

import DiskChart, { type SectorDisco } from '@/components/charts/DiskChart';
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
    { name: 'Sistema Operativo', value: redondear(so) },
    { name: 'Bases de Datos', value: redondear(bd) },
    { name: 'Archivos de Log', value: redondear(logs) },
    { name: 'Otros Archivos', value: redondear(otros) },
    { name: 'Espacio Libre', value: redondear(libre) },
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
  const actual = discos[indice < discos.length ? indice : 0];

  return (
    <div className="bg-surface p-6 rounded-xl border border-border shadow-sm transition-colors duration-200">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between mb-4 gap-2">
        <h3 className="text-title font-semibold text-lg">Almacenamiento de Disco</h3>
        {discos.length > 1 && (
          <div className="flex items-center gap-2 bg-body p-1 rounded-lg border border-border shadow-sm">
            <button
              onClick={() => setIndice((i) => (i - 1 + discos.length) % discos.length)}
              className="px-2 py-1 text-xs font-semibold text-light hover:text-title rounded bg-surface border border-border hover:bg-body/50 transition-colors cursor-pointer"
              aria-label="Disco anterior"
            >
              &larr;
            </button>
            <span className="text-xs text-light px-1">{(indice < discos.length ? indice : 0) + 1}/{discos.length}</span>
            <button
              onClick={() => setIndice((i) => (i + 1) % discos.length)}
              className="px-2 py-1 text-xs font-semibold text-light hover:text-title rounded bg-surface border border-border hover:bg-body/50 transition-colors cursor-pointer"
              aria-label="Disco siguiente"
            >
              &rarr;
            </button>
          </div>
        )}
      </div>

      {actual ? (
        <>
          <p className="text-xs font-mono text-main truncate" title={actual.etiqueta}>
            {actual.etiqueta} · {actual.disco.usage_pct}% usado · {actual.disco.free_gb} GB libres
          </p>
          <DiskChart data={desglose(actual.disco)} />
        </>
      ) : (
        <div className="flex h-64 items-center justify-center text-light text-sm">Esperando datos del servidor...</div>
      )}
    </div>
  );
}
