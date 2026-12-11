"use client";

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { ChevronLeft, ChevronRight, Download, Loader2, RefreshCw, Search } from 'lucide-react';

import { CabeceraPagina } from '@/components/ui/Panel';
import { useCarga } from '@/hooks/useCarga';
import { extraerMensajeError } from '@/services/api';
import {
  exportarAuditoria,
  getAuditoria,
  type CambioAuditoria,
  type CategoriaAuditoria,
  type FiltrosAuditoria,
  type RegistroAuditoria,
} from '@/services/auditoriaService';
import { getEmpleados } from '@/services/authService';
import { formatoFechaHora } from '@/services/formato';
import { getServidores } from '@/services/servidorService';
import { useUsuarioActual } from '@/services/sesion';

const POR_PAGINA = 50;
const CAMBIOS_VISIBLES = 3;

const CATEGORIAS: { valor: CategoriaAuditoria | ''; texto: string }[] = [
  { valor: '', texto: 'Todo' },
  { valor: 'configuracion', texto: 'Configuración' },
  { valor: 'alertas', texto: 'Alertas' },
  { valor: 'accesos', texto: 'Accesos' },
  { valor: 'informes', texto: 'Informes' },
];

const TONO: Record<CategoriaAuditoria, string> = {
  configuracion: 'border-main/40 text-main',
  alertas: 'border-warn/40 text-warn',
  accesos: 'border-ok/40 text-ok',
  informes: 'border-border text-light',
};

const TIPO_OBJETIVO: Record<string, string> = { servidor: 'Servidor', usuario: 'Usuario', empresa: 'Empresa' };

/** Fecha del selector (día local) a instante ISO; `diaSiguiente` para el límite superior, que no se incluye. */
function inicioDelDia(fecha: string, diaSiguiente = false) {
  if (!fecha) return undefined;
  const [anio, mes, dia] = fecha.split('-').map(Number);
  return new Date(anio, mes - 1, dia + (diaSiguiente ? 1 : 0)).toISOString();
}

function valor(dato: unknown) {
  if (dato === null || dato === undefined || dato === '') return 'vacío';
  if (dato === true) return 'sí';
  if (dato === false) return 'no';
  if (typeof dato === 'number') return dato.toLocaleString('es-ES');
  return String(dato);
}

function Cambios({ cambios }: { cambios: CambioAuditoria[] }) {
  const [todos, setTodos] = useState(false);
  const visibles = todos ? cambios : cambios.slice(0, CAMBIOS_VISIBLES);
  return (
    <ul className="mt-1.5 flex flex-col gap-0.5 font-mono text-[11.5px]">
      {visibles.map((cambio) => (
        <li key={cambio.campo} className="flex flex-wrap gap-x-1.5">
          <span className="text-light">{cambio.campo}:</span>
          <span className="text-light line-through decoration-light/50">{valor(cambio.antes)}</span>
          <span className="text-light" aria-hidden>→</span>
          <span className="sr-only">pasa a</span>
          <span className="text-title">{valor(cambio.despues)}</span>
        </li>
      ))}
      {cambios.length > CAMBIOS_VISIBLES && (
        <li>
          <button onClick={() => setTodos(!todos)} className="text-main underline-offset-2 hover:underline">
            {todos ? 'Ver menos' : `y ${cambios.length - CAMBIOS_VISIBLES} más`}
          </button>
        </li>
      )}
    </ul>
  );
}

function Accion({ registro }: { registro: RegistroAuditoria }) {
  const tono = registro.accion === 'sesion.fallido' ? 'border-danger/40 text-danger' : TONO[registro.categoria];
  return (
    <span className={`inline-block whitespace-nowrap rounded-sm border px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-[0.06em] ${tono}`}>
      {registro.accion_texto}
    </span>
  );
}

export default function AuditoriaPage() {
  const router = useRouter();
  const usuarioActual = useUsuarioActual();
  const esAdmin = usuarioActual?.rol === 'admin';

  // Solo los administradores consultan el registro (la API también lo exige)
  useEffect(() => {
    if (usuarioActual && !esAdmin) router.replace('/dashboard');
  }, [usuarioActual, esAdmin, router]);

  return esAdmin ? <Registro /> : null;
}

function Registro() {
  const [categoria, setCategoria] = useState<CategoriaAuditoria | ''>('');
  const [usuario, setUsuario] = useState('');
  const [servidor, setServidor] = useState('');
  const [desde, setDesde] = useState('');
  const [hasta, setHasta] = useState('');
  const [busqueda, setBusqueda] = useState('');
  const [q, setQ] = useState('');
  const [pagina, setPagina] = useState(0);
  const [exportando, setExportando] = useState(false);
  const [errorExportar, setErrorExportar] = useState('');

  // La búsqueda se lanza al dejar de escribir
  useEffect(() => {
    const temporizador = window.setTimeout(() => {
      setQ(busqueda.trim());
      setPagina(0);
    }, 350);
    return () => window.clearTimeout(temporizador);
  }, [busqueda]);

  const filtros: FiltrosAuditoria = {
    categoria: categoria || undefined,
    usuario,
    servidor_id: servidor,
    desde: inicioDelDia(desde),
    hasta: inicioDelDia(hasta, true),
    q,
  };
  const registros = useCarga(
    () => getAuditoria(filtros, POR_PAGINA, pagina * POR_PAGINA),
    `auditoria:${JSON.stringify(filtros)}:${pagina}`,
  );
  const empleados = useCarga(getEmpleados, 'empleados');
  const servidores = useCarga(getServidores, 'servidores');

  const filtrar = <T,>(cambiar: (valor: T) => void) => (valor: T) => {
    cambiar(valor);
    setPagina(0);
  };
  const hayFiltros = Boolean(categoria || usuario || servidor || desde || hasta || busqueda);
  const quitarFiltros = () => {
    setCategoria('');
    setUsuario('');
    setServidor('');
    setDesde('');
    setHasta('');
    setBusqueda('');
    setQ('');
    setPagina(0);
  };

  const exportar = async () => {
    setExportando(true);
    setErrorExportar('');
    try {
      await exportarAuditoria(filtros);
      registros.recargar(); // la exportación también queda registrada
    } catch (error) {
      setErrorExportar(extraerMensajeError(error, 'No se pudo exportar el registro.'));
    } finally {
      setExportando(false);
    }
  };

  const total = registros.datos?.total ?? 0;
  const lista = registros.datos?.registros ?? [];
  const paginas = Math.max(1, Math.ceil(total / POR_PAGINA));
  const selector = 'input w-auto cursor-pointer bg-surface py-[7px] font-mono text-[13px]';

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-5">
      <CabeceraPagina
        ruta="Administración / Auditoría"
        titulo="Registro de auditoría"
        descripcion="Quién ha hecho qué y cuándo: cambios de configuración con su valor anterior y el nuevo, alertas reconocidas o resueltas, accesos al panel e informes descargados. No se puede modificar ni borrar; los registros se guardan un año."
      >
        <button onClick={exportar} disabled={exportando || total === 0} className="btn-secundario" title="Descarga en CSV los registros que coinciden con los filtros">
          {exportando ? <Loader2 size={15} className="animate-spin" /> : <Download size={15} />}
          Exportar CSV
        </button>
      </CabeceraPagina>

      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex max-w-full overflow-x-auto rounded border border-border bg-surface p-0.5" role="group" aria-label="Categoría">
            {CATEGORIAS.map(({ valor: opcion, texto }) => (
              <button
                key={texto}
                onClick={() => filtrar(setCategoria)(opcion)}
                aria-pressed={categoria === opcion}
                className={`shrink-0 rounded-sm px-3 py-1.5 text-xs transition-colors ${categoria === opcion ? 'bg-raised font-medium text-title' : 'text-light hover:text-title'}`}
              >
                {texto}
              </button>
            ))}
          </div>
          <label className="relative min-w-[220px] flex-1 sm:max-w-[320px]">
            <span className="sr-only">Buscar</span>
            <Search size={14} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-light" />
            <input
              type="search"
              value={busqueda}
              onChange={(e) => setBusqueda(e.target.value)}
              placeholder="Buscar en el detalle, objetivo o IP"
              className="input bg-surface py-[7px] pl-8 text-[13px]"
            />
          </label>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label>
            <span className="sr-only">Usuario</span>
            <select value={usuario} onChange={(e) => filtrar(setUsuario)(e.target.value)} className={`${selector} max-w-[260px]`}>
              <option value="">Cualquier usuario</option>
              {(empleados.datos ?? []).map((empleado) => <option key={empleado.id} value={empleado.email}>{empleado.email}</option>)}
            </select>
          </label>
          <label>
            <span className="sr-only">Servidor</span>
            <select value={servidor} onChange={(e) => filtrar(setServidor)(e.target.value)} className={`${selector} min-w-[180px]`}>
              <option value="">Cualquier servidor</option>
              {[...(servidores.datos ?? [])].sort((a, b) => a.nombre.localeCompare(b.nombre))
                .map((srv) => <option key={srv.id} value={srv.id}>{srv.nombre}</option>)}
            </select>
          </label>
          <label className="flex items-center gap-1.5 text-xs text-light">
            Desde
            <input type="date" value={desde} max={hasta || undefined} onChange={(e) => filtrar(setDesde)(e.target.value)} className={selector} />
          </label>
          <label className="flex items-center gap-1.5 text-xs text-light">
            Hasta
            <input type="date" value={hasta} min={desde || undefined} onChange={(e) => filtrar(setHasta)(e.target.value)} className={selector} />
          </label>
          {hayFiltros && (
            <button onClick={quitarFiltros} className="px-2 text-xs text-light underline-offset-2 hover:text-title hover:underline">
              Quitar filtros
            </button>
          )}
          <button onClick={registros.recargar} className="btn-icono ml-auto" title="Actualizar" aria-label="Actualizar">
            <RefreshCw size={15} className={registros.cargando ? 'animate-spin' : ''} />
          </button>
        </div>
      </div>

      {(errorExportar || registros.error) ? (
        <div className="aviso-error">{errorExportar || extraerMensajeError(registros.error, 'No se pudo cargar el registro.')}</div>
      ) : null}

      {/* relative: el texto sr-only de la cabecera es absoluto y, sin esto, ensancharía la página en móvil */}
      <div className="panel relative overflow-x-auto">
        <table className="tabla">
          <thead>
            <tr>
              <th scope="col" className="!pl-4">Fecha</th>
              <th scope="col">Usuario · IP</th>
              <th scope="col">Acción</th>
              <th scope="col">Objetivo</th>
              <th scope="col" className="!pr-4">Detalle</th>
            </tr>
          </thead>
          <tbody>
            {registros.cargando && !registros.datos ? (
              <tr><td colSpan={5} className="py-12 text-center text-light"><Loader2 className="mx-auto animate-spin text-main" /></td></tr>
            ) : lista.length === 0 ? (
              <tr>
                <td colSpan={5} className="py-12 text-center text-light">
                  {hayFiltros ? 'Ningún registro coincide con los filtros.' : 'Todavía no hay nada registrado.'}
                </td>
              </tr>
            ) : (
              lista.map((registro) => (
                <tr key={registro.id} className="align-top">
                  <td className="whitespace-nowrap !pl-4 font-mono text-xs text-light">{formatoFechaHora(registro.momento)}</td>
                  <td className="max-w-[240px]">
                    <span className="block truncate" title={registro.usuario_email ?? undefined}>
                      {registro.usuario_email ?? <span className="text-light">—</span>}
                    </span>
                    {registro.ip && <span className="block font-mono text-[11px] text-light">desde {registro.ip}</span>}
                  </td>
                  <td><Accion registro={registro} /></td>
                  <td className="max-w-[200px]">
                    {registro.objetivo_nombre ? (
                      <>
                        <span className="block truncate text-title" title={registro.objetivo_nombre}>{registro.objetivo_nombre}</span>
                        {registro.objetivo_tipo && (
                          <span className="block font-mono text-[10px] uppercase tracking-[0.06em] text-light">
                            {TIPO_OBJETIVO[registro.objetivo_tipo] ?? registro.objetivo_tipo}
                          </span>
                        )}
                      </>
                    ) : <span className="text-light">—</span>}
                  </td>
                  <td className="min-w-[300px] !pr-4">
                    {registro.detalle}
                    {registro.cambios && registro.cambios.length > 0 && <Cambios cambios={registro.cambios} />}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {total > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-light">
          <span className="font-mono">
            {(pagina * POR_PAGINA + 1).toLocaleString('es-ES')}–{Math.min(total, (pagina + 1) * POR_PAGINA).toLocaleString('es-ES')} de {total.toLocaleString('es-ES')}
          </span>
          <div className="flex items-center gap-1.5">
            <button onClick={() => setPagina(pagina - 1)} disabled={pagina === 0} className="btn-secundario px-2.5 py-1 text-xs">
              <ChevronLeft size={14} /> Anterior
            </button>
            <span className="px-1 font-mono">{pagina + 1} / {paginas}</span>
            <button onClick={() => setPagina(pagina + 1)} disabled={pagina + 1 >= paginas} className="btn-secundario px-2.5 py-1 text-xs">
              Siguiente <ChevronRight size={14} />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
