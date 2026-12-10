"use client";

import { useState } from 'react';
import { BellOff, Check, Eye, Loader2 } from 'lucide-react';

import { CabeceraPagina } from '@/components/ui/Panel';
import { useAhora } from '@/hooks/useAhora';
import { useCarga } from '@/hooks/useCarga';
import { avisarCambioAlertas, getAlertas, reconocerAlerta, resolverAlerta, type Alerta } from '@/services/alertaService';
import { extraerMensajeError } from '@/services/api';
import { duracion, formatoFechaHora, formatoNumero, haceTiempo } from '@/services/formato';

type Pestana = 'activas' | 'resueltas' | 'todas';
type FiltroGravedad = 'todas' | 'critico' | 'aviso';
type FiltroTipo = 'todos' | 'metricas' | 'servicios' | 'conexion';

const PESTANAS: { valor: Pestana; texto: string }[] = [
  { valor: 'activas', texto: 'Activas' },
  { valor: 'resueltas', texto: 'Resueltas' },
  { valor: 'todas', texto: 'Todas' },
];

const METRICAS: Record<string, { nombre: string; unidad: string }> = {
  cpu: { nombre: 'CPU', unidad: '%' },
  ram: { nombre: 'RAM', unidad: '%' },
  disco: { nombre: 'Disco', unidad: '%' },
  red: { nombre: 'Latencia', unidad: 'ms' },
};

const esDeServicio = (alerta: Alerta) => alerta.clave.startsWith('servicio');

function tipoDe(alerta: Alerta): FiltroTipo {
  if (esDeServicio(alerta)) return 'servicios';
  if (alerta.clave === 'conexion') return 'conexion';
  return 'metricas';
}

function etiquetaTipo(alerta: Alerta) {
  if (esDeServicio(alerta)) return 'Servicio';
  if (alerta.clave === 'conexion') return 'Conexión';
  return METRICAS[alerta.clave]?.nombre ?? alerta.clave;
}

const RESOLUCION: Record<string, string> = {
  automatica: 'se resolvió sola',
  manual: 'resuelta a mano',
  sin_vigilancia: 'resuelta al dejar de vigilarse',
  migracion: 'del sistema de alertas anterior',
};

function Gravedad({ alerta }: { alerta: Alerta }) {
  const critica = alerta.gravedad === 'critico';
  if (alerta.estado === 'resuelta') {
    return (
      <span className="whitespace-nowrap font-mono text-[11px] uppercase tracking-[0.04em] text-light">
        ✓ {critica ? 'Crítico' : 'Aviso'}
      </span>
    );
  }
  return (
    <span className={`whitespace-nowrap font-mono text-[11px] font-bold uppercase tracking-[0.04em] ${critica ? 'text-danger' : 'text-warn'}`}>
      ● {critica ? 'Crítico' : 'Aviso'}
    </span>
  );
}

function Detalle({ alerta, ahora }: { alerta: Alerta; ahora: number }) {
  const metrica = METRICAS[alerta.clave];
  const activa = alerta.estado === 'activa';
  const notas: React.ReactNode[] = [];

  if (activa && metrica && alerta.valor !== null && alerta.limite !== null) {
    notas.push(
      <span key="valor">
        ahora {formatoNumero(alerta.valor, 0)} {metrica.unidad} · límite {formatoNumero(alerta.limite, 0)} {metrica.unidad}
      </span>,
    );
  }
  if (!activa && alerta.resolucion) {
    const quien = alerta.resolucion === 'manual' && alerta.reconocida_por ? ` por ${alerta.reconocida_por}` : '';
    notas.push(<span key="resolucion">{RESOLUCION[alerta.resolucion] ?? alerta.resolucion}{quien}</span>);
  } else if (alerta.reconocida_por && alerta.reconocida_en) {
    notas.push(
      <span key="reconocida" className="text-main">
        <Eye size={11} className="mr-1 inline align-[-1px]" aria-hidden="true" />
        {alerta.reconocida_por} la está mirando · {haceTiempo(alerta.reconocida_en, ahora)}
      </span>,
    );
  }
  if (alerta.silenciada) {
    notas.push(
      <span key="silenciada">
        <BellOff size={11} className="mr-1 inline align-[-1px]" aria-hidden="true" />
        sin notificar (mantenimiento)
      </span>,
    );
  }

  return (
    <>
      <span className={`block ${activa ? 'text-title' : 'text-light'}`}>{alerta.mensaje}</span>
      {notas.length > 0 && (
        <span className="mt-0.5 flex flex-wrap gap-x-3 gap-y-0.5 font-mono text-[11px] text-light">{notas}</span>
      )}
    </>
  );
}

function Kpi({ etiqueta, valor, tono }: { etiqueta: string; valor: number; tono: string }) {
  return (
    <div className="panel flex flex-col gap-2.5 p-4">
      <span className="etiqueta">{etiqueta}</span>
      <span className={`font-mono text-[30px] font-medium leading-none ${valor > 0 ? tono : 'text-title'}`}>{valor}</span>
    </div>
  );
}

export default function AlertsPage() {
  const ahora = useAhora(30000);
  const [pestana, setPestana] = useState<Pestana>('activas');
  const [gravedad, setGravedad] = useState<FiltroGravedad>('todas');
  const [tipo, setTipo] = useState<FiltroTipo>('todos');
  const [servidor, setServidor] = useState('todos');
  const [ocupada, setOcupada] = useState<number | null>(null);
  const [errorAccion, setErrorAccion] = useState('');

  // Se piden también las resueltas para poder consultarlas sin cambiar de página
  const alertas = useCarga(() => getAlertas('todas', 300), 'alertas', 10000);
  const lista = alertas.datos ?? [];

  const actuar = async (alerta: Alerta, accion: (id: number) => Promise<Alerta>, mensajeError: string) => {
    setOcupada(alerta.id);
    setErrorAccion('');
    try {
      await accion(alerta.id);
      alertas.recargar();
      avisarCambioAlertas();
    } catch (error) {
      setErrorAccion(extraerMensajeError(error, mensajeError));
    } finally {
      setOcupada(null);
    }
  };

  const activas = lista.filter((a) => a.estado === 'activa');
  const hace24h = ahora - 24 * 3600 * 1000;
  const resueltasHoy = lista.filter((a) => a.estado === 'resuelta' && a.resuelta_en && new Date(a.resuelta_en).getTime() >= hace24h);
  const cuenta: Record<Pestana, number> = { activas: activas.length, resueltas: lista.length - activas.length, todas: lista.length };
  const servidores = [...new Map(lista.map((a) => [a.servidor_id, a.servidor_nombre])).entries()]
    .sort((a, b) => a[1].localeCompare(b[1]));

  const visibles = lista.filter((a) =>
    (pestana === 'todas' || (pestana === 'activas') === (a.estado === 'activa'))
    && (gravedad === 'todas' || a.gravedad === gravedad)
    && (tipo === 'todos' || tipoDe(a) === tipo)
    && (servidor === 'todos' || a.servidor_id === servidor));

  const hayFiltros = gravedad !== 'todas' || tipo !== 'todos' || servidor !== 'todos';
  const selector = 'input w-auto cursor-pointer bg-surface py-[7px] font-mono text-[13px]';

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-5">
      <CabeceraPagina
        ruta="Infraestructura / Alertas"
        titulo="Alertas"
        descripcion="Problemas abiertos y su historial: métricas por encima de su límite durante un tiempo, servicios vigilados que fallan y agentes que dejan de enviar datos. Se resuelven solas cuando el problema desaparece."
      >
        <div className="flex rounded border border-border bg-surface p-0.5" role="group" aria-label="Estado de las alertas">
          {PESTANAS.map(({ valor, texto }) => (
            <button
              key={valor}
              onClick={() => setPestana(valor)}
              aria-pressed={pestana === valor}
              className={`rounded-sm px-3 py-1.5 text-xs transition-colors ${pestana === valor ? 'bg-raised font-medium text-title' : 'text-light hover:text-title'}`}
            >
              {texto} <span className="font-mono opacity-70">{cuenta[valor]}</span>
            </button>
          ))}
        </div>
      </CabeceraPagina>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Kpi etiqueta="Críticas activas" valor={activas.filter((a) => a.gravedad === 'critico').length} tono="text-danger" />
        <Kpi etiqueta="Avisos activos" valor={activas.filter((a) => a.gravedad === 'aviso').length} tono="text-warn" />
        <Kpi etiqueta="Resueltas en 24 h" valor={resueltasHoy.length} tono="text-ok" />
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <label>
          <span className="sr-only">Gravedad</span>
          <select value={gravedad} onChange={(e) => setGravedad(e.target.value as FiltroGravedad)} className={selector}>
            <option value="todas">Cualquier gravedad</option>
            <option value="critico">Críticas</option>
            <option value="aviso">Avisos</option>
          </select>
        </label>
        <label>
          <span className="sr-only">Tipo</span>
          <select value={tipo} onChange={(e) => setTipo(e.target.value as FiltroTipo)} className={selector}>
            <option value="todos">Cualquier tipo</option>
            <option value="metricas">Métricas</option>
            <option value="servicios">Servicios</option>
            <option value="conexion">Conexión del agente</option>
          </select>
        </label>
        <label>
          <span className="sr-only">Servidor</span>
          <select value={servidor} onChange={(e) => setServidor(e.target.value)} className={`${selector} min-w-[180px]`}>
            <option value="todos">Todos los servidores</option>
            {servidores.map(([id, nombre]) => <option key={id} value={id}>{nombre}</option>)}
          </select>
        </label>
        {hayFiltros && (
          <button
            onClick={() => { setGravedad('todas'); setTipo('todos'); setServidor('todos'); }}
            className="px-2 text-xs text-light underline-offset-2 hover:text-title hover:underline"
          >
            Quitar filtros
          </button>
        )}
      </div>

      {(errorAccion || alertas.error) ? (
        <div className="aviso-error">{errorAccion || extraerMensajeError(alertas.error, 'No se pudieron cargar las alertas.')}</div>
      ) : null}

      {/* relative: el texto sr-only de la cabecera es absoluto y, sin esto, ensancharía la página en móvil */}
      <div className="panel relative overflow-x-auto">
        <table className="tabla">
          <thead>
            <tr>
              <th scope="col" className="!pl-4">Gravedad</th>
              <th scope="col">Tipo</th>
              <th scope="col">Problema</th>
              <th scope="col">Servidor</th>
              <th scope="col">Inicio</th>
              <th scope="col">Duración</th>
              <th scope="col" className="!pr-4 text-right"><span className="sr-only">Acciones</span></th>
            </tr>
          </thead>
          <tbody>
            {alertas.cargando ? (
              <tr><td colSpan={7} className="py-12 text-center text-light"><Loader2 className="mx-auto animate-spin text-main" /></td></tr>
            ) : visibles.length === 0 ? (
              <tr>
                <td colSpan={7} className="py-12 text-center text-light">
                  {hayFiltros ? 'Ninguna alerta coincide con los filtros.'
                    : pestana === 'activas' ? 'No hay alertas activas. Todo en orden.' : 'No hay alertas en esta vista.'}
                </td>
              </tr>
            ) : (
              visibles.map((alerta) => {
                const activa = alerta.estado === 'activa';
                return (
                  <tr key={alerta.id}>
                    <td className="!pl-4"><Gravedad alerta={alerta} /></td>
                    <td>
                      <span className="flex flex-wrap gap-1">
                        <span className="whitespace-nowrap rounded-sm border border-border px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-[0.06em] text-light">
                          {etiquetaTipo(alerta)}
                        </span>
                        {alerta.tipo === 'anomalia' && (
                          <span
                            className="whitespace-nowrap rounded-sm border border-main/40 px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-[0.06em] text-main"
                            title="Valor inusual para esta hora según el comportamiento aprendido del servidor"
                          >
                            Anomalía
                          </span>
                        )}
                      </span>
                    </td>
                    <td className="min-w-[280px]"><Detalle alerta={alerta} ahora={ahora} /></td>
                    <td className="whitespace-nowrap">{alerta.servidor_nombre}</td>
                    <td className="whitespace-nowrap font-mono text-xs text-light">{formatoFechaHora(alerta.tiempo)}</td>
                    <td className="whitespace-nowrap font-mono text-xs">
                      {activa
                        ? <span className="text-title">{duracion(alerta.tiempo, ahora)}</span>
                        : <span className="text-light">duró {duracion(alerta.tiempo, alerta.resuelta_en ?? ahora)}</span>}
                    </td>
                    <td className="!pr-4">
                      {activa && (
                        <div className="flex items-center justify-end gap-1.5">
                          {!alerta.reconocida_por && (
                            <button
                              onClick={() => actuar(alerta, reconocerAlerta, 'No se pudo reconocer la alerta.')}
                              disabled={ocupada === alerta.id}
                              title="Indica a los demás que alguien se está ocupando; la alerta sigue activa"
                              className="btn-secundario whitespace-nowrap px-2.5 py-1 text-xs"
                            >
                              <Eye size={13} />
                              Reconocer
                            </button>
                          )}
                          <button
                            onClick={() => actuar(alerta, resolverAlerta, 'No se pudo resolver la alerta.')}
                            disabled={ocupada === alerta.id}
                            title="Darla por resuelta. Si el problema sigue, se volverá a abrir"
                            className="btn-secundario whitespace-nowrap px-2.5 py-1 text-xs"
                          >
                            {ocupada === alerta.id ? <Loader2 size={13} className="animate-spin" /> : <Check size={13} />}
                            Resolver
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
