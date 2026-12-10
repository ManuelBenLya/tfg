"use client";

import { useState } from 'react';
import { ListChecks, Loader2, Pencil, Plus, Search, Trash2 } from 'lucide-react';

import Casilla from './Casilla';
import { ESTADOS_PROBLEMA, ETIQUETA_ARRANQUE, EstadoServicio, NOMBRE_ORIGEN } from './Estado';
import Modal from './Modal';
import { useCarga } from '@/hooks/useCarga';
import { extraerMensajeError } from '@/services/api';
import { haceTiempo, resumenDetalle } from '@/services/formato';
import {
  actualizarComprobacion, borrarComprobacion, crearComprobacion, getComprobaciones, getServiciosServidor, guardarVigilados,
} from '@/services/servicioService';
import type {
  Arranque, ComprobacionHttp, DatosComprobacion, DetalleServicio, EstadoServicio as TipoEstado, Origen, ServiciosServidor,
  ServicioVigilado,
} from '@/services/tipos';

// Mismos límites que el backend (MAX_VIGILADOS_POR_SERVIDOR y MAX_COMPROBACIONES_POR_SERVIDOR)
const MAX_VIGILADOS = 100;
const MAX_COMPROBACIONES = 20;
const ORDEN_ORIGENES: Origen[] = ['sistema', 'docker', 'kubernetes', 'http'];

type Filtro = 'todos' | 'activos' | 'parados' | 'problemas' | 'elegidos';

interface Fila {
  origen: Origen;
  nombre: string;
  descripcion: string | null;
  estado: TipoEstado | null;
  arranque: Arranque | null;
  detalle: DetalleServicio | null;
  vigiladoAntes: boolean;
}

const clave = (origen: Origen, nombre: string) => `${origen}|${nombre}`;

/** Une lo que informa el agente con los vigilados que ya no aparecen (p. ej. contenedores borrados). */
function filasDe(datos: ServiciosServidor): Fila[] {
  const filas: Fila[] = datos.disponibles
    .filter((s) => s.origen !== 'http')
    .map((s) => ({ ...s, vigiladoAntes: s.vigilado }));
  const presentes = new Set(filas.map((f) => clave(f.origen, f.nombre)));
  for (const v of datos.vigilados) {
    if (v.origen !== 'http' && !presentes.has(clave(v.origen, v.nombre))) {
      filas.push({ ...v, vigiladoAntes: true });
    }
  }
  // Los ya vigilados arriba; el orden no cambia al marcar para que la lista no salte
  return filas.sort((a, b) => Number(b.vigiladoAntes) - Number(a.vigiladoAntes) || a.nombre.localeCompare(b.nombre));
}

const CUMPLE: Record<Filtro, (fila: Fila, elegidos: Set<string>) => boolean> = {
  todos: () => true,
  activos: (f) => f.estado === 'activo',
  parados: (f) => f.estado === 'detenido',
  problemas: (f) => f.estado === 'fallido' || f.estado === 'degradado' || f.estado === 'no_encontrado',
  elegidos: (f, elegidos) => elegidos.has(clave(f.origen, f.nombre)),
};

const FILTROS: { valor: Filtro; texto: string }[] = [
  { valor: 'todos', texto: 'Todos' },
  { valor: 'activos', texto: 'Activos' },
  { valor: 'parados', texto: 'Detenidos' },
  { valor: 'problemas', texto: 'Con fallos' },
  { valor: 'elegidos', texto: 'Vigilados' },
];

const AYUDA_ORIGEN: Partial<Record<Origen, string>> = {
  docker: 'Los contenedores de Compose se agrupan como proyecto/servicio: todas sus réplicas cuentan como un servicio.',
  kubernetes: 'Workloads del clúster como espacio/tipo/nombre. Degradado: no están listas todas las réplicas.',
};

function Pestanas({ pestanas, activa, onChange, contar }: {
  pestanas: Origen[];
  activa: Origen;
  onChange: (origen: Origen) => void;
  contar: (origen: Origen) => { total: number; problemas: number };
}) {
  if (pestanas.length < 2) return null;
  return (
    <div className="flex gap-1 border-b border-border" role="tablist" aria-label="Origen de los servicios">
      {pestanas.map((origen) => {
        const { total, problemas } = contar(origen);
        const seleccionada = origen === activa;
        return (
          <button
            key={origen}
            role="tab"
            aria-selected={seleccionada}
            onClick={() => onChange(origen)}
            className={`-mb-px flex items-center gap-1.5 border-b-2 px-3 py-2 text-sm transition-colors ${
              seleccionada ? 'border-main text-title' : 'border-transparent text-light hover:text-title'
            }`}
          >
            {NOMBRE_ORIGEN[origen]}
            <span className="font-mono text-[11px] opacity-70">{total}</span>
            {problemas > 0 && <span className="font-mono text-[11px] font-bold text-danger" title="Vigilados con problemas">!{problemas}</span>}
          </button>
        );
      })}
    </div>
  );
}

function ListaServicios({ filas, elegidos, editable, lleno, onAlternar, origen }: {
  filas: Fila[];
  elegidos: Set<string>;
  editable: boolean;
  lleno: boolean;
  onAlternar: (clave: string) => void;
  origen: Origen;
}) {
  const [busqueda, setBusqueda] = useState('');
  const [filtro, setFiltro] = useState<Filtro>('todos');
  const texto = busqueda.trim().toLowerCase();
  const visibles = filas.filter((f) =>
    CUMPLE[filtro](f, elegidos) &&
    (!texto || f.nombre.toLowerCase().includes(texto) || (f.descripcion ?? '').toLowerCase().includes(texto)),
  );

  return (
    <>
      <div className="flex flex-col gap-2.5">
        {AYUDA_ORIGEN[origen] && <p className="text-xs text-light">{AYUDA_ORIGEN[origen]}</p>}
        <div className="relative">
          <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-light" aria-hidden="true" />
          <input
            type="search"
            value={busqueda}
            onChange={(e) => setBusqueda(e.target.value)}
            placeholder="Buscar por nombre o descripción..."
            className="input pl-9"
            aria-label="Buscar servicio"
          />
        </div>
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filtrar por estado">
          {FILTROS.map(({ valor, texto: etiqueta }) => {
            const total = filas.filter((f) => CUMPLE[valor](f, elegidos)).length;
            return (
              <button
                key={valor}
                onClick={() => setFiltro(valor)}
                aria-pressed={filtro === valor}
                className={`rounded-sm border px-2 py-1 font-mono text-[11px] uppercase tracking-[0.04em] transition-colors ${
                  filtro === valor ? 'border-main/60 bg-main/10 text-main' : 'border-border text-light hover:text-title'
                }`}
              >
                {etiqueta} <span className="opacity-70">{total}</span>
              </button>
            );
          })}
        </div>
      </div>

      <ul className="flex max-h-[42vh] min-h-[160px] flex-col overflow-y-auto rounded border border-border">
        {visibles.length === 0 ? (
          <li className="flex flex-1 items-center justify-center p-6 text-center text-sm text-light">Ningún servicio coincide con el filtro.</li>
        ) : (
          visibles.map((fila) => {
            const id = clave(fila.origen, fila.nombre);
            const marcada = elegidos.has(id);
            const problema = marcada && fila.estado !== null && ESTADOS_PROBLEMA.includes(fila.estado);
            const detalle = resumenDetalle(fila.detalle);
            const contenido = (
              <>
                <span className="flex min-w-0 flex-1 flex-col">
                  <span className={`truncate font-mono text-[13px] ${problema ? 'text-danger' : 'text-title'}`}>{fila.nombre}</span>
                  {(fila.descripcion || detalle) && (
                    <span className="truncate text-xs text-light" title={[fila.descripcion, detalle].filter(Boolean).join(' · ')}>
                      {fila.descripcion}
                      {fila.descripcion && detalle && ' · '}
                      {detalle && <span className="font-mono">{detalle}</span>}
                    </span>
                  )}
                </span>
                <span className="hidden w-24 shrink-0 text-xs text-light sm:block">{fila.arranque ? ETIQUETA_ARRANQUE[fila.arranque] : ''}</span>
                <span className="w-28 shrink-0 text-right"><EstadoServicio estado={fila.estado} vigilado={marcada} /></span>
              </>
            );
            return (
              <li key={id} className="border-b border-border last:border-b-0">
                {editable ? (
                  <Casilla
                    marcada={marcada}
                    deshabilitada={!marcada && lleno}
                    onChange={() => onAlternar(id)}
                    className="px-3 py-2 hover:bg-raised/50"
                  >
                    {contenido}
                  </Casilla>
                ) : (
                  <div className="flex items-center gap-3 px-3 py-2">
                    {marcada && <span className="etiqueta text-main">Vigilado</span>}
                    {contenido}
                  </div>
                )}
              </li>
            );
          })
        )}
      </ul>
    </>
  );
}

const VACIA: DatosComprobacion = { nombre: '', url: 'http://localhost:', codigo_esperado: null, latencia_max_ms: null };

function FormComprobacion({ inicial, onGuardar, onCancelar }: {
  inicial: DatosComprobacion;
  onGuardar: (datos: DatosComprobacion) => Promise<void>;
  onCancelar: () => void;
}) {
  const [datos, setDatos] = useState(inicial);
  const [codigo, setCodigo] = useState(inicial.codigo_esperado?.toString() ?? '');
  const [latencia, setLatencia] = useState(inicial.latencia_max_ms?.toString() ?? '');
  const [guardando, setGuardando] = useState(false);

  const enviar = async (e: React.FormEvent) => {
    e.preventDefault();
    setGuardando(true);
    try {
      await onGuardar({
        nombre: datos.nombre.trim(),
        url: datos.url.trim(),
        codigo_esperado: codigo ? Number(codigo) : null,
        latencia_max_ms: latencia ? Number(latencia) : null,
      });
    } finally {
      setGuardando(false);
    }
  };

  return (
    <form onSubmit={enviar} className="flex flex-col gap-3 rounded border border-border bg-raised/40 p-3">
      <div className="grid gap-3 sm:grid-cols-[1fr_2fr]">
        <label className="flex flex-col gap-1.5">
          <span className="etiqueta">Nombre</span>
          <input className="input font-mono" required maxLength={100} value={datos.nombre} placeholder="tienda-web"
                 onChange={(e) => setDatos({ ...datos, nombre: e.target.value })} />
        </label>
        <label className="flex flex-col gap-1.5">
          <span className="etiqueta">URL</span>
          <input className="input font-mono" required type="url" maxLength={500} value={datos.url} placeholder="http://localhost:8080/health"
                 onChange={(e) => setDatos({ ...datos, url: e.target.value })} />
        </label>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="flex flex-col gap-1.5">
          <span className="etiqueta">Código esperado · opcional</span>
          <input className="input font-mono" type="number" min={100} max={599} value={codigo} placeholder="cualquier 2xx o 3xx"
                 onChange={(e) => setCodigo(e.target.value)} />
        </label>
        <label className="flex flex-col gap-1.5">
          <span className="etiqueta">Latencia máxima · ms · opcional</span>
          <input className="input font-mono" type="number" min={1} max={60000} value={latencia} placeholder="sin límite"
                 onChange={(e) => setLatencia(e.target.value)} />
        </label>
      </div>
      <div className="flex justify-end gap-2">
        <button type="button" onClick={onCancelar} className="btn-secundario">Cancelar</button>
        <button type="submit" disabled={guardando} className="btn-primario">
          {guardando && <Loader2 size={16} className="animate-spin" />}
          Guardar comprobación
        </button>
      </div>
    </form>
  );
}

type CargaComprobaciones = ReturnType<typeof useCarga<ComprobacionHttp[]>>;

/** Comprobaciones HTTP del servidor: se guardan al momento (no dependen del botón Guardar). */
function SeccionHttp({ servidorId, editable, vigilados, comprobaciones, onCambio }: {
  servidorId: string;
  editable: boolean;
  vigilados: ServicioVigilado[];
  comprobaciones: CargaComprobaciones;
  onCambio: () => void;
}) {
  const [editando, setEditando] = useState<ComprobacionHttp | 'nueva' | null>(null);
  const [confirmarBorrado, setConfirmarBorrado] = useState<number | null>(null);
  const [error, setError] = useState('');
  const estados = new Map(vigilados.map((v) => [v.nombre, v]));
  const lista = comprobaciones.datos ?? [];

  const guardar = async (datos: DatosComprobacion) => {
    setError('');
    try {
      if (editando === 'nueva') await crearComprobacion(servidorId, datos);
      else if (editando) await actualizarComprobacion(servidorId, editando.id, datos);
      setEditando(null);
      comprobaciones.recargar();
      onCambio();
    } catch (err) {
      setError(extraerMensajeError(err, 'No se pudo guardar la comprobación.'));
    }
  };

  const borrar = async (id: number) => {
    setError('');
    try {
      await borrarComprobacion(servidorId, id);
      setConfirmarBorrado(null);
      comprobaciones.recargar();
      onCambio();
    } catch (err) {
      setError(extraerMensajeError(err, 'No se pudo borrar la comprobación.'));
    }
  };

  return (
    <div className="flex flex-col gap-3">
      <p className="text-xs text-light">
        El agente pide cada URL una vez por minuto desde el propio servidor (sirven direcciones internas como localhost).
        Fallido: no responde o devuelve un código inesperado. Degradado: tarda más de la latencia máxima. Se vigilan siempre.
      </p>
      {error && <div className="aviso-error" role="alert">{error}</div>}
      {Boolean(comprobaciones.error) && <div className="aviso-error">{extraerMensajeError(comprobaciones.error, 'No se pudieron cargar las comprobaciones.')}</div>}

      <ul className="flex flex-col rounded border border-border">
        {comprobaciones.datos === undefined ? (
          <li className="flex justify-center p-6"><Loader2 className="animate-spin text-main" /></li>
        ) : lista.length === 0 ? (
          <li className="p-6 text-center text-sm text-light">No hay comprobaciones HTTP en este servidor.</li>
        ) : (
          lista.map((c) => {
            const vigilado = estados.get(c.nombre);
            const detalle = resumenDetalle(vigilado?.detalle);
            return (
              <li key={c.id} className="flex items-center gap-3 border-b border-border px-3 py-2 last:border-b-0">
                <span className="flex min-w-0 flex-1 flex-col">
                  <span className="truncate font-mono text-[13px] text-title">{c.nombre}</span>
                  <span className="truncate font-mono text-xs text-light" title={c.url}>
                    {c.url}
                    {detalle && ` · ${detalle}`}
                  </span>
                </span>
                <span className="w-28 shrink-0 text-right"><EstadoServicio estado={vigilado?.estado ?? null} vigilado /></span>
                {editable && (
                  confirmarBorrado === c.id ? (
                    <span className="flex shrink-0 gap-1.5">
                      <button onClick={() => borrar(c.id)} className="btn-peligro !px-2 !py-1 text-xs">Borrar</button>
                      <button onClick={() => setConfirmarBorrado(null)} className="btn-secundario !px-2 !py-1 text-xs">No</button>
                    </span>
                  ) : (
                    <span className="flex shrink-0">
                      <button onClick={() => setEditando(c)} className="btn-icono" aria-label={`Editar ${c.nombre}`} title="Editar">
                        <Pencil size={15} />
                      </button>
                      <button onClick={() => setConfirmarBorrado(c.id)} className="btn-icono hover:!text-danger" aria-label={`Borrar ${c.nombre}`} title="Borrar">
                        <Trash2 size={15} />
                      </button>
                    </span>
                  )
                )}
              </li>
            );
          })
        )}
      </ul>

      {editable && (editando ? (
        <FormComprobacion
          key={editando === 'nueva' ? 'nueva' : editando.id}
          inicial={editando === 'nueva' ? VACIA : editando}
          onGuardar={guardar}
          onCancelar={() => setEditando(null)}
        />
      ) : (
        <button
          onClick={() => setEditando('nueva')}
          disabled={lista.length >= MAX_COMPROBACIONES}
          className="btn-secundario self-start"
        >
          <Plus size={16} /> Nueva comprobación
        </button>
      ))}
    </div>
  );
}

function Contenido({ servidorId, datos, editable, onClose, onGuardado, ahora }: {
  servidorId: string;
  datos: ServiciosServidor;
  editable: boolean;
  onClose: () => void;
  onGuardado: () => void;
  ahora: number;
}) {
  const [filas] = useState(() => filasDe(datos));
  const vigiladosIniciales = datos.vigilados.filter((v) => v.origen !== 'http').map((v) => clave(v.origen, v.nombre));
  const [elegidos, setElegidos] = useState(() => new Set(vigiladosIniciales));
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState('');

  const vigiladosHttp = datos.vigilados.filter((v) => v.origen === 'http');
  // Se cargan aquí para que el contador de la pestaña refleje las que se crean o borran
  const comprobaciones = useCarga(() => getComprobaciones(servidorId), `comprobaciones|${servidorId}`);
  const totalHttp = comprobaciones.datos?.length ?? vigiladosHttp.length;
  const pestanas = ORDEN_ORIGENES.filter((o) =>
    o === 'http' ? editable || vigiladosHttp.length > 0 : filas.some((f) => f.origen === o),
  );
  // Se abre en la primera pestaña con algún vigilado con problemas, o en la primera
  const [pestana, setPestana] = useState<Origen>(() =>
    pestanas.find((o) => datos.vigilados.some((v) => v.origen === o && v.estado && ESTADOS_PROBLEMA.includes(v.estado)))
    ?? pestanas[0] ?? 'sistema',
  );

  const contar = (origen: Origen) => {
    const vigiladosOrigen = datos.vigilados.filter((v) => v.origen === origen);
    return {
      total: origen === 'http' ? totalHttp : filas.filter((f) => f.origen === origen).length,
      problemas: vigiladosOrigen.filter((v) => v.estado && ESTADOS_PROBLEMA.includes(v.estado)).length,
    };
  };

  const cambiado = elegidos.size !== vigiladosIniciales.length || vigiladosIniciales.some((c) => !elegidos.has(c));
  const lleno = elegidos.size >= MAX_VIGILADOS;

  const alternar = (id: string) => {
    setElegidos((previos) => {
      const nuevos = new Set(previos);
      if (!nuevos.delete(id)) nuevos.add(id);
      return nuevos;
    });
  };

  const guardar = async () => {
    setGuardando(true);
    setError('');
    try {
      const servicios = [...elegidos].map((id) => {
        const separador = id.indexOf('|');
        return { origen: id.slice(0, separador) as Origen, nombre: id.slice(separador + 1) };
      });
      await guardarVigilados(servidorId, servicios);
      onGuardado();
      onClose();
    } catch (err) {
      setError(extraerMensajeError(err, 'No se pudo guardar la selección.'));
      setGuardando(false);
    }
  };

  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-text">
        {editable
          ? 'Marca los servicios importantes: si alguno falla, se degrada, se detiene o desaparece, se crea una alerta y se avisa por los canales configurados.'
          : 'Servicios que informa el agente de este servidor. Solo un administrador puede elegir cuáles se vigilan.'}
        {datos.actualizado && (
          <span className="mt-1 block font-mono text-xs text-light">
            {filas.length} servicios · lista recibida {haceTiempo(datos.actualizado, ahora)}
          </span>
        )}
      </p>

      {error && <div className="aviso-error" role="alert">{error}</div>}

      <Pestanas pestanas={pestanas} activa={pestana} onChange={setPestana} contar={contar} />

      {pestana === 'http' ? (
        <SeccionHttp
          servidorId={servidorId}
          editable={editable}
          vigilados={vigiladosHttp}
          comprobaciones={comprobaciones}
          onCambio={onGuardado}
        />
      ) : (
        <ListaServicios
          key={pestana}
          origen={pestana}
          filas={filas.filter((f) => f.origen === pestana)}
          elegidos={elegidos}
          editable={editable}
          lleno={lleno}
          onAlternar={alternar}
        />
      )}

      {editable ? (
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
          <span className={`font-mono text-xs ${lleno ? 'text-warn' : 'text-light'}`}>
            {elegidos.size} vigilados{lleno && ` · máximo ${MAX_VIGILADOS}`}
            {totalHttp > 0 && ` + ${totalHttp} HTTP`}
          </span>
          <div className="flex gap-2.5">
            <button onClick={onClose} className="btn-secundario">{cambiado ? 'Cancelar' : 'Cerrar'}</button>
            <button onClick={guardar} disabled={guardando || !cambiado} className="btn-primario">
              {guardando && <Loader2 size={16} className="animate-spin" />}
              Guardar selección
            </button>
          </div>
        </div>
      ) : (
        <div className="flex justify-end border-t border-border pt-4">
          <button onClick={onClose} className="btn-secundario">Cerrar</button>
        </div>
      )}
    </div>
  );
}

/** Servicios de un servidor por origen y elección de los que se vigilan (solo administradores). */
export default function ModalServicios({ servidorId, nombreServidor, editable, onClose, onGuardado, ahora }: {
  servidorId: string;
  nombreServidor: string;
  editable: boolean;
  onClose: () => void;
  onGuardado: () => void;
  ahora: number;
}) {
  const servicios = useCarga(() => getServiciosServidor(servidorId), `servicios|${servidorId}`);
  const datos = servicios.datos;

  return (
    <Modal titulo={`Servicios · ${nombreServidor}`} icono={ListChecks} onClose={onClose} ancho="max-w-3xl">
      {servicios.error ? (
        <div className="aviso-error">{extraerMensajeError(servicios.error, 'No se pudo cargar la lista de servicios.')}</div>
      ) : !datos ? (
        <div className="flex justify-center py-10"><Loader2 className="animate-spin text-main" /></div>
      ) : !datos.actualizado && datos.vigilados.length === 0 ? (
        <div className="flex flex-col gap-3 text-sm text-text">
          <p>El agente de este servidor todavía no ha enviado su lista de servicios.</p>
          <p className="text-light">
            Comprueba que está en marcha y actualizado (versión con soporte de servicios). La lista llega en el primer minuto
            y se renueva cada 60 segundos. Si lo ejecutas con <code className="font-mono text-text">--sin-servicios</code>, no la enviará.
          </p>
          <div className="flex justify-end border-t border-border pt-4">
            <button onClick={onClose} className="btn-secundario">Cerrar</button>
          </div>
        </div>
      ) : (
        <Contenido servidorId={servidorId} datos={datos} editable={editable} onClose={onClose} onGuardado={onGuardado} ahora={ahora} />
      )}
    </Modal>
  );
}
