"use client";

import { useState } from 'react';
import { Loader2, Play, RotateCw, Search, Square } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';

import Modal from '@/components/ui/Modal';
import Panel, { CabeceraPagina, SinDatos } from '@/components/ui/Panel';
import { ESTADOS_GRAVES, ESTADOS_PROBLEMA, EstadoServicio, EtiquetaOrigen, NOMBRE_ORIGEN } from '@/components/ui/Estado';
import { useAhora } from '@/hooks/useAhora';
import { useCarga } from '@/hooks/useCarga';
import { extraerMensajeError } from '@/services/api';
import { formatoFechaHora, haceTiempo, resumenDetalle } from '@/services/formato';
import { getAcciones, getVigilados, pedirAccion } from '@/services/servicioService';
import { useUsuarioActual } from '@/services/sesion';
import type { AccionRegistro, AccionServicio, EstadoAccion, Origen, ServicioVigilado } from '@/services/tipos';

const EN_CURSO: EstadoAccion[] = ['pendiente', 'enviada'];
// Durante este tiempo se muestra junto al servicio el resultado de su última acción
const MS_RESULTADO_VISIBLE = 10 * 60 * 1000;
// Tras terminar una acción, el agente envía el estado nuevo en unos segundos: se consulta más a menudo
const MS_TRAS_ACCION = 30 * 1000;
const ORDEN_ORIGENES: Origen[] = ['sistema', 'docker', 'kubernetes', 'http'];

const ACCION: Record<AccionServicio, { texto: string; enCurso: string; hecho: string; icono: LucideIcon }> = {
  reiniciar: { texto: 'Reiniciar', enCurso: 'Reiniciando', hecho: 'Reiniciado', icono: RotateCw },
  parar: { texto: 'Parar', enCurso: 'Parando', hecho: 'Parado', icono: Square },
  arrancar: { texto: 'Arrancar', enCurso: 'Arrancando', hecho: 'Arrancado', icono: Play },
};

const ESTADO_ACCION: Record<EstadoAccion, { texto: string; clase: string; simbolo: string }> = {
  pendiente: { texto: 'En cola', clase: 'text-warn', simbolo: '◌' },
  enviada: { texto: 'Ejecutando', clase: 'text-warn', simbolo: '◐' },
  completada: { texto: 'Completada', clase: 'text-ok', simbolo: '✓' },
  fallida: { texto: 'Fallida', clase: 'font-bold text-danger', simbolo: '✕' },
  caducada: { texto: 'Caducada', clase: 'text-light', simbolo: '–' },
};

type FiltroEstado = 'todos' | 'problemas' | 'correctos';

const claveServicio = (s: { servidor_id: string; origen: Origen; nombre: string }) => `${s.servidor_id}|${s.origen}|${s.nombre}`;
const etiqueta = (origen: Origen, nombre: string) => (origen === 'sistema' ? nombre : `[${origen}] ${nombre}`);

/** Acciones que tienen sentido según el estado: no se ofrece arrancar lo que ya funciona. */
function accionesSegunEstado(servicio: ServicioVigilado): AccionServicio[] {
  const caido = servicio.estado === null || ESTADOS_GRAVES.includes(servicio.estado);
  let orden: AccionServicio[];
  if (servicio.origen === 'kubernetes') {
    // En Kubernetes "arrancar" restaura las réplicas de un workload parado (0 réplicas)
    orden = servicio.estado === 'detenido' ? ['arrancar'] : ['reiniciar', 'parar'];
  } else {
    orden = caido ? ['arrancar', 'reiniciar'] : ['reiniciar', 'parar'];
  }
  return orden.filter((accion) => servicio.acciones.includes(accion));
}

function EstadoDeAccion({ estado }: { estado: EstadoAccion }) {
  const { texto, clase, simbolo } = ESTADO_ACCION[estado];
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap font-mono text-[11px] uppercase tracking-[0.04em] ${clase}`}>
      <span aria-hidden="true">{simbolo}</span>{texto}
    </span>
  );
}

function ConfirmarAccion({ servicio, accion, onClose, onPedida }: {
  servicio: ServicioVigilado;
  accion: AccionServicio;
  onClose: () => void;
  onPedida: () => void;
}) {
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState('');
  const k8s = servicio.origen === 'kubernetes';
  const explicacion: Record<AccionServicio, string> = {
    reiniciar: k8s
      ? 'Los pods se renuevan poco a poco (rollout restart): si hay varias réplicas, no debería haber corte.'
      : 'Habrá un corte breve mientras se reinicia.',
    parar: k8s
      ? 'Se escala a 0 réplicas: dejará de funcionar hasta que lo arranques, y entonces recuperará las réplicas que tenía.'
      : 'Dejará de funcionar hasta que lo arranques de nuevo.',
    arrancar: k8s ? 'Se restauran las réplicas que tenía antes de pararlo.' : 'El agente lo pondrá en marcha.',
  };

  const confirmar = async () => {
    setEnviando(true);
    setError('');
    try {
      await pedirAccion(servicio.servidor_id, { origen: servicio.origen, nombre: servicio.nombre }, accion);
      onPedida();
      onClose();
    } catch (err) {
      setError(extraerMensajeError(err, 'No se pudo pedir la acción.'));
      setEnviando(false);
    }
  };

  return (
    <Modal titulo={`${ACCION[accion].texto} servicio`} icono={ACCION[accion].icono} onClose={onClose}>
      <div className="flex flex-col gap-4 text-sm text-text">
        <p>
          ¿{ACCION[accion].texto} <span className="font-mono text-title">{etiqueta(servicio.origen, servicio.nombre)}</span> en{' '}
          <span className="font-medium text-title">{servicio.servidor_nombre}</span>?
        </p>
        <p className="text-light">{explicacion[accion]}</p>
        <p className="text-xs text-light">
          El agente la ejecuta en los próximos segundos y la acción queda registrada en el historial con tu usuario.
        </p>
        {error && <div className="aviso-error" role="alert">{error}</div>}
        <div className="flex justify-end gap-2.5 border-t border-border pt-4">
          <button onClick={onClose} className="btn-secundario">Cancelar</button>
          <button onClick={confirmar} disabled={enviando} className={accion === 'parar' ? 'btn-peligro' : 'btn-primario'}>
            {enviando && <Loader2 size={16} className="animate-spin" />}
            {ACCION[accion].texto}
          </button>
        </div>
      </div>
    </Modal>
  );
}

function CeldaAcciones({ servicio, ultima, ahora, onPedir }: {
  servicio: ServicioVigilado;
  ultima: AccionRegistro | undefined;
  ahora: number;
  onPedir: (accion: AccionServicio) => void;
}) {
  if (ultima && EN_CURSO.includes(ultima.estado)) {
    return (
      <span className="inline-flex items-center gap-1.5 whitespace-nowrap font-mono text-xs text-warn">
        <Loader2 size={13} className="animate-spin" />
        {ACCION[ultima.accion].enCurso}{ultima.estado === 'pendiente' ? ' · en cola' : '...'}
      </span>
    );
  }
  const disponibles = accionesSegunEstado(servicio);
  const reciente = ultima?.terminada && ahora - new Date(ultima.terminada).getTime() < MS_RESULTADO_VISIBLE ? ultima : undefined;
  return (
    <div className="flex flex-col items-end gap-1">
      {disponibles.length > 0 ? (
        <div className="flex gap-1.5">
          {disponibles.map((accion) => {
            const Icono = ACCION[accion].icono;
            return (
              <button
                key={accion}
                onClick={() => onPedir(accion)}
                className={`${accion === 'parar' ? 'btn-peligro' : 'btn-secundario'} whitespace-nowrap px-2 py-1 text-xs`}
              >
                <Icono size={12} /> {ACCION[accion].texto}
              </button>
            );
          })}
        </div>
      ) : (
        <span
          className="cursor-help text-xs text-light"
          title={servicio.origen === 'http'
            ? 'Las comprobaciones HTTP solo se vigilan'
            : 'El agente de este servidor no ofrece acciones: actívalas en su menú («Permitir acciones desde el panel») '
              + 'o arráncalo con --permitir-acciones, con «Enviar la lista de servicios» activado'}
        >
          —
        </span>
      )}
      {reciente && (
        <span className={`max-w-[220px] truncate font-mono text-[11px] ${ESTADO_ACCION[reciente.estado].clase}`} title={reciente.resultado ?? undefined}>
          {ESTADO_ACCION[reciente.estado].simbolo}{' '}
          {reciente.estado === 'completada' ? ACCION[reciente.accion].hecho : `${ACCION[reciente.accion].texto}: ${ESTADO_ACCION[reciente.estado].texto.toLowerCase()}`}
          {' '}{haceTiempo(reciente.terminada!, ahora)}
        </span>
      )}
    </div>
  );
}

export default function ServiciosPage() {
  const usuario = useUsuarioActual();
  const esAdmin = usuario?.rol === 'admin';
  const ahora = useAhora(5000);
  const [busqueda, setBusqueda] = useState('');
  const [origen, setOrigen] = useState<Origen | 'todos'>('todos');
  const [estado, setEstado] = useState<FiltroEstado>('todos');
  const [servidor, setServidor] = useState('todos');
  const [confirmar, setConfirmar] = useState<{ servicio: ServicioVigilado; accion: AccionServicio } | null>(null);

  // Con alguna acción en curso, el historial se consulta cada 2,5 s hasta que termine
  const [rapido, setRapido] = useState(false);
  const acciones = useCarga(() => getAcciones(), 'acciones', rapido ? 2500 : 20000);
  const historial = acciones.datos ?? [];
  const enCurso = historial.some((a) => EN_CURSO.includes(a.estado));
  if (enCurso !== rapido) setRapido(enCurso);
  const recienTerminada = historial.some((a) => a.terminada && ahora - new Date(a.terminada).getTime() < MS_TRAS_ACCION);
  const vigilados = useCarga(() => getVigilados(), 'vigilados-servicios', enCurso || recienTerminada ? 3000 : 20000);
  const lista = vigilados.datos ?? [];

  const ultimas = new Map<string, AccionRegistro>();
  for (const accion of historial) {
    if (!ultimas.has(claveServicio(accion))) ultimas.set(claveServicio(accion), accion);
  }
  const servidores = [...new Map(lista.map((s) => [s.servidor_id, s.servidor_nombre])).entries()]
    .sort((a, b) => a[1].localeCompare(b[1]));
  const origenes = ORDEN_ORIGENES.filter((o) => lista.some((s) => s.origen === o));

  const texto = busqueda.trim().toLowerCase();
  const problema = (s: ServicioVigilado) => s.estado !== null && ESTADOS_PROBLEMA.includes(s.estado);
  const filtrados = lista.filter((s) =>
    (origen === 'todos' || s.origen === origen) &&
    (servidor === 'todos' || s.servidor_id === servidor) &&
    (estado === 'todos' || (estado === 'problemas') === problema(s)) &&
    (!texto || s.nombre.toLowerCase().includes(texto) || (s.descripcion ?? '').toLowerCase().includes(texto)),
  );
  const historialVisible = historial.filter((a) => servidor === 'todos' || a.servidor_id === servidor).slice(0, 50);
  const conProblemas = lista.filter(problema).length;

  const pedida = () => {
    setRapido(true);
    acciones.recargar();
  };

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-5">
      <CabeceraPagina
        ruta="Infraestructura / Servicios"
        titulo="Servicios"
        descripcion="Servicios vigilados de todos tus servidores: sistema, contenedores, Kubernetes y comprobaciones HTTP."
      >
        <div className="flex rounded border border-border bg-surface p-0.5" role="group" aria-label="Filtrar por estado">
          {([['todos', 'Todos'], ['problemas', 'Con problemas'], ['correctos', 'Correctos']] as [FiltroEstado, string][]).map(([valor, nombre]) => (
            <button
              key={valor}
              onClick={() => setEstado(valor)}
              aria-pressed={estado === valor}
              className={`rounded-sm px-3 py-1.5 text-xs transition-colors ${estado === valor ? 'bg-raised font-medium text-title' : 'text-light hover:text-title'}`}
            >
              {nombre}
            </button>
          ))}
        </div>
      </CabeceraPagina>

      <div className="flex flex-wrap items-center gap-2.5">
        <div className="relative min-w-[220px] flex-1">
          <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-light" aria-hidden="true" />
          <input
            type="search"
            value={busqueda}
            onChange={(e) => setBusqueda(e.target.value)}
            placeholder="Buscar servicio..."
            className="input pl-9"
            aria-label="Buscar servicio"
          />
        </div>
        {origenes.length > 1 && (
          <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filtrar por origen">
            {(['todos', ...origenes] as (Origen | 'todos')[]).map((valor) => (
              <button
                key={valor}
                onClick={() => setOrigen(valor)}
                aria-pressed={origen === valor}
                className={`rounded-sm border px-2 py-1 font-mono text-[11px] uppercase tracking-[0.04em] transition-colors ${
                  origen === valor ? 'border-main/60 bg-main/10 text-main' : 'border-border text-light hover:text-title'
                }`}
              >
                {valor === 'todos' ? 'Todos' : NOMBRE_ORIGEN[valor]}
              </button>
            ))}
          </div>
        )}
        {servidores.length > 1 && (
          <select value={servidor} onChange={(e) => setServidor(e.target.value)} className="input w-auto" aria-label="Filtrar por servidor">
            <option value="todos">Todos los servidores</option>
            {servidores.map(([id, nombre]) => <option key={id} value={id}>{nombre}</option>)}
          </select>
        )}
      </div>

      {vigilados.error ? <div className="aviso-error">{extraerMensajeError(vigilados.error, 'No se pudieron cargar los servicios.')}</div> : null}

      <Panel
        titulo="Servicios vigilados"
        extra={lista.length > 0 && (
          <span className="font-mono text-xs text-light">
            {lista.length} vigilados
            {conProblemas > 0 && <span className="font-bold text-danger"> · {conProblemas} con problemas</span>}
          </span>
        )}
      >
        {vigilados.datos === undefined ? (
          <SinDatos alto="h-32"><Loader2 className="animate-spin text-main" /></SinDatos>
        ) : lista.length === 0 ? (
          <SinDatos alto="h-32">
            {esAdmin
              ? 'Todavía no vigilas ningún servicio. En Servidores, pulsa el botón de servicios de un servidor para elegirlos o crear comprobaciones HTTP.'
              : 'No hay servicios vigilados en tus servidores.'}
          </SinDatos>
        ) : filtrados.length === 0 ? (
          <SinDatos alto="h-32">Ningún servicio coincide con los filtros.</SinDatos>
        ) : (
          <div className="-mx-4 -mb-4 overflow-x-auto">
            <table className="tabla">
              <thead>
                <tr>
                  <th scope="col" className="!pl-4">Servicio</th>
                  <th scope="col">Servidor</th>
                  <th scope="col">Estado</th>
                  <th scope="col">Detalle</th>
                  <th scope="col" className={esAdmin ? undefined : '!pr-4'}>Desde</th>
                  {esAdmin && <th scope="col" className="!pr-4 text-right">Acciones</th>}
                </tr>
              </thead>
              <tbody>
                {filtrados.map((servicio) => {
                  const detalle = resumenDetalle(servicio.detalle);
                  const grave = servicio.estado !== null && ESTADOS_GRAVES.includes(servicio.estado);
                  return (
                    <tr key={servicio.id}>
                      <th scope="row" className="!pl-4">
                        <span className="flex items-center gap-2">
                          <EtiquetaOrigen origen={servicio.origen} />
                          <span className={`font-mono text-[13px] ${grave ? 'font-medium text-danger' : 'text-title'}`}>{servicio.nombre}</span>
                        </span>
                        {servicio.descripcion && (
                          <span className="block max-w-[340px] truncate text-xs text-light" title={servicio.descripcion}>{servicio.descripcion}</span>
                        )}
                      </th>
                      <td className="whitespace-nowrap">{servicio.servidor_nombre}</td>
                      <td><EstadoServicio estado={servicio.estado} vigilado /></td>
                      <td className="max-w-[280px] truncate font-mono text-xs text-light" title={detalle || undefined}>{detalle || '—'}</td>
                      <td className={`whitespace-nowrap font-mono text-xs text-light ${esAdmin ? '' : '!pr-4'}`}>
                        {servicio.cambio_estado ? haceTiempo(servicio.cambio_estado, ahora) : '—'}
                      </td>
                      {esAdmin && (
                        <td className="!pr-4 text-right">
                          <CeldaAcciones
                            servicio={servicio}
                            ultima={ultimas.get(claveServicio(servicio))}
                            ahora={ahora}
                            onPedir={(accion) => setConfirmar({ servicio, accion })}
                          />
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      <Panel titulo="Historial de acciones" extra={<span className="font-mono text-xs text-light">últimas {historialVisible.length}</span>}>
        {acciones.error ? (
          <div className="aviso-error">{extraerMensajeError(acciones.error, 'No se pudo cargar el historial.')}</div>
        ) : historialVisible.length === 0 ? (
          <SinDatos alto="h-24">
            Aún no se ha pedido ninguna acción. Para poder reiniciar, parar o arrancar servicios, activa en el agente del
            servidor «Permitir acciones desde el panel» (o arráncalo con --permitir-acciones) y deja marcado «Enviar la
            lista de servicios».
          </SinDatos>
        ) : (
          <div className="-mx-4 -mb-4 overflow-x-auto">
            <table className="tabla">
              <thead>
                <tr>
                  <th scope="col" className="!pl-4">Fecha</th>
                  <th scope="col">Servidor</th>
                  <th scope="col">Servicio</th>
                  <th scope="col">Acción</th>
                  <th scope="col">Usuario</th>
                  <th scope="col">Estado</th>
                  <th scope="col" className="!pr-4">Resultado</th>
                </tr>
              </thead>
              <tbody>
                {historialVisible.map((accion) => (
                  <tr key={accion.id}>
                    <td className="!pl-4 whitespace-nowrap font-mono text-xs text-light">{formatoFechaHora(accion.creada)}</td>
                    <td className="whitespace-nowrap">{accion.servidor_nombre}</td>
                    <td>
                      <span className="flex items-center gap-2">
                        <EtiquetaOrigen origen={accion.origen} />
                        <span className="font-mono text-[13px] text-title">{accion.nombre}</span>
                      </span>
                    </td>
                    <td className="whitespace-nowrap">{ACCION[accion.accion].texto}</td>
                    <td className="whitespace-nowrap text-xs text-light">{accion.usuario_email ?? '—'}</td>
                    <td><EstadoDeAccion estado={accion.estado} /></td>
                    <td className="!pr-4 min-w-[220px] text-xs text-light">{accion.resultado ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      {confirmar && (
        <ConfirmarAccion
          servicio={confirmar.servicio}
          accion={confirmar.accion}
          onClose={() => setConfirmar(null)}
          onPedida={pedida}
        />
      )}
    </div>
  );
}
