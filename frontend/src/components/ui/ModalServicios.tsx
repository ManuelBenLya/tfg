"use client";

import { useState } from 'react';
import { ListChecks, Loader2, Search } from 'lucide-react';

import Casilla from './Casilla';
import { ESTADOS_PROBLEMA, ETIQUETA_ARRANQUE, EstadoServicio } from './Estado';
import Modal from './Modal';
import { useCarga } from '@/hooks/useCarga';
import { extraerMensajeError } from '@/services/api';
import { haceTiempo } from '@/services/formato';
import { getServiciosServidor, guardarVigilados } from '@/services/servicioService';
import type { Arranque, EstadoServicio as TipoEstado, ServiciosServidor } from '@/services/tipos';

// Mismo límite que el backend (MAX_VIGILADOS_POR_SERVIDOR)
const MAX_VIGILADOS = 100;

type Filtro = 'todos' | 'activos' | 'parados' | 'problemas' | 'elegidos';

interface Fila {
  nombre: string;
  descripcion: string | null;
  estado: TipoEstado | null;
  arranque: Arranque | null;
  vigiladoAntes: boolean;
}

/** Une lo que informa el agente con los vigilados que ya no aparecen (p. ej. desinstalados). */
function filasDe(datos: ServiciosServidor): Fila[] {
  const filas: Fila[] = datos.disponibles.map((s) => ({ ...s, vigiladoAntes: s.vigilado }));
  const nombres = new Set(filas.map((f) => f.nombre));
  for (const v of datos.vigilados) {
    if (!nombres.has(v.nombre)) {
      filas.push({ nombre: v.nombre, descripcion: v.descripcion, estado: v.estado, arranque: v.arranque, vigiladoAntes: true });
    }
  }
  // Los ya vigilados arriba; el orden no cambia al marcar para que la lista no salte
  return filas.sort((a, b) => Number(b.vigiladoAntes) - Number(a.vigiladoAntes) || a.nombre.localeCompare(b.nombre));
}

const CUMPLE: Record<Filtro, (fila: Fila, elegidos: Set<string>) => boolean> = {
  todos: () => true,
  activos: (f) => f.estado === 'activo',
  parados: (f) => f.estado === 'detenido',
  problemas: (f) => f.estado === 'fallido' || f.estado === 'no_encontrado',
  elegidos: (f, elegidos) => elegidos.has(f.nombre),
};

const FILTROS: { valor: Filtro; texto: string }[] = [
  { valor: 'todos', texto: 'Todos' },
  { valor: 'activos', texto: 'Activos' },
  { valor: 'parados', texto: 'Detenidos' },
  { valor: 'problemas', texto: 'Fallidos' },
  { valor: 'elegidos', texto: 'Vigilados' },
];

function Contenido({ servidorId, datos, editable, onClose, onGuardado, ahora }: {
  servidorId: string;
  datos: ServiciosServidor;
  editable: boolean;
  onClose: () => void;
  onGuardado: () => void;
  ahora: number;
}) {
  const [filas] = useState(() => filasDe(datos));
  const [elegidos, setElegidos] = useState(() => new Set(datos.vigilados.map((v) => v.nombre)));
  const [busqueda, setBusqueda] = useState('');
  const [filtro, setFiltro] = useState<Filtro>('todos');
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState('');

  const texto = busqueda.trim().toLowerCase();
  const visibles = filas.filter((f) =>
    CUMPLE[filtro](f, elegidos) &&
    (!texto || f.nombre.toLowerCase().includes(texto) || (f.descripcion ?? '').toLowerCase().includes(texto)),
  );
  const cambiado = elegidos.size !== datos.vigilados.length || datos.vigilados.some((v) => !elegidos.has(v.nombre));
  const lleno = elegidos.size >= MAX_VIGILADOS;

  const alternar = (nombre: string) => {
    setElegidos((previos) => {
      const nuevos = new Set(previos);
      if (!nuevos.delete(nombre)) nuevos.add(nombre);
      return nuevos;
    });
  };

  const guardar = async () => {
    setGuardando(true);
    setError('');
    try {
      await guardarVigilados(servidorId, [...elegidos]);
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
          ? 'Marca los servicios importantes: si alguno falla, se detiene o desaparece, se crea una alerta y se avisa por los canales configurados.'
          : 'Servicios que informa el agente de este servidor. Solo un administrador puede elegir cuáles se vigilan.'}
        {datos.actualizado && (
          <span className="mt-1 block font-mono text-xs text-light">
            {filas.length} servicios · lista recibida {haceTiempo(datos.actualizado, ahora)}
          </span>
        )}
      </p>

      {error && <div className="aviso-error" role="alert">{error}</div>}

      <div className="flex flex-col gap-2.5">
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

      <ul className="flex max-h-[46vh] min-h-[160px] flex-col overflow-y-auto rounded border border-border">
        {visibles.length === 0 ? (
          <li className="flex flex-1 items-center justify-center p-6 text-center text-sm text-light">Ningún servicio coincide con el filtro.</li>
        ) : (
          visibles.map((fila) => {
            const marcada = elegidos.has(fila.nombre);
            const problema = marcada && fila.estado !== null && ESTADOS_PROBLEMA.includes(fila.estado);
            const contenido = (
              <>
                <span className="flex min-w-0 flex-1 flex-col">
                  <span className={`truncate font-mono text-[13px] ${problema ? 'text-danger' : 'text-title'}`}>{fila.nombre}</span>
                  {fila.descripcion && <span className="truncate text-xs text-light" title={fila.descripcion}>{fila.descripcion}</span>}
                </span>
                <span className="hidden w-24 shrink-0 text-xs text-light sm:block">{fila.arranque ? ETIQUETA_ARRANQUE[fila.arranque] : ''}</span>
                <span className="w-28 shrink-0 text-right"><EstadoServicio estado={fila.estado} vigilado={marcada} /></span>
              </>
            );
            return (
              <li key={fila.nombre} className="border-b border-border last:border-b-0">
                {editable ? (
                  <Casilla
                    marcada={marcada}
                    deshabilitada={!marcada && lleno}
                    onChange={() => alternar(fila.nombre)}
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

      {editable ? (
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
          <span className={`font-mono text-xs ${lleno ? 'text-warn' : 'text-light'}`}>
            {elegidos.size} vigilados{lleno && ` · máximo ${MAX_VIGILADOS}`}
          </span>
          <div className="flex gap-2.5">
            <button onClick={onClose} className="btn-secundario">Cancelar</button>
            <button onClick={guardar} disabled={guardando || !cambiado} className="btn-primario">
              {guardando && <Loader2 size={16} className="animate-spin" />}
              Guardar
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

/** Lista de servicios de un servidor y elección de los que se vigilan (solo administradores). */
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
