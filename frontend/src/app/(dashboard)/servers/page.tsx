"use client";

import { useState } from 'react';
import { BellOff, FileText, KeyRound, ListChecks, Loader2, Pencil, Plus, Search, SlidersHorizontal, Trash2, Users } from 'lucide-react';

import { ESTADOS_PROBLEMA, EstadoServidor } from '@/components/ui/Estado';
import ModalAsignarUsuarios from '@/components/ui/ModalAsignarUsuarios';
import ModalNuevoServidor from '@/components/ui/ModalNuevoServidor';
import ModalServicios from '@/components/ui/ModalServicios';
import ModalToken from '@/components/ui/ModalToken';
import ModalReglasAlerta, { estaSilenciado, resumenReglas } from '@/components/ui/ModalReglasAlerta';
import { CabeceraPagina } from '@/components/ui/Panel';
import { useAhora } from '@/hooks/useAhora';
import { useCarga } from '@/hooks/useCarga';
import { extraerMensajeError } from '@/services/api';
import { getVigilados } from '@/services/servicioService';
import {
  descargarReportePdf,
  eliminarServidor,
  getServidores,
  regenerarToken,
  renombrarServidor,
  type Servidor,
} from '@/services/servidorService';
import { useUsuarioActual } from '@/services/sesion';
import type { ServicioVigilado } from '@/services/tipos';

function ResumenServicios({ vigilados }: { vigilados: ServicioVigilado[] }) {
  if (vigilados.length === 0) return <span className="text-light">—</span>;
  const problemas = vigilados.filter((s) => s.estado && ESTADOS_PROBLEMA.includes(s.estado)).length;
  return (
    <span className="whitespace-nowrap font-mono text-xs">
      <span className="text-text">{vigilados.length} vigilados</span>
      {problemas > 0
        ? <span className="font-bold text-danger"> · {problemas} ✕</span>
        : <span className="text-ok"> · ok</span>}
    </span>
  );
}

export default function ServersPage() {
  const usuario = useUsuarioActual();
  const esAdmin = usuario?.rol === 'admin';
  const ahora = useAhora();

  const servidores = useCarga(getServidores, 'servidores', 15000);
  const vigilados = useCarga(() => getVigilados(), 'vigilados-todos', 20000);
  const lista = servidores.datos ?? [];

  const [busqueda, setBusqueda] = useState('');
  const [servidorEditando, setServidorEditando] = useState<Servidor | null>(null);
  const [servidorAsignando, setServidorAsignando] = useState<Servidor | null>(null);
  const [servidorServicios, setServidorServicios] = useState<Servidor | null>(null);
  const [mostrarModalNuevo, setMostrarModalNuevo] = useState(false);
  const [tokenNuevo, setTokenNuevo] = useState<{ nombre: string; token: string } | null>(null);
  const [descargando, setDescargando] = useState<string | null>(null);

  const handleDownloadPDF = async (servidor: Servidor) => {
    setDescargando(servidor.id);
    try {
      const blob = await descargarReportePdf(servidor.id);
      const url = window.URL.createObjectURL(blob);
      const enlace = document.createElement('a');
      enlace.href = url;
      enlace.download = `Reporte_${servidor.nombre}.pdf`;
      document.body.appendChild(enlace);
      enlace.click();
      enlace.remove();
      window.URL.revokeObjectURL(url);
    } catch (error) {
      alert(extraerMensajeError(error, 'Hubo un problema al generar el informe PDF.'));
    } finally {
      setDescargando(null);
    }
  };

  const handleEliminarServidor = async (servidor: Servidor) => {
    if (!window.confirm(`¿Seguro que quieres eliminar "${servidor.nombre}"? Se borrarán todas sus métricas, alertas y servicios vigilados, y no se puede deshacer.`)) {
      return;
    }
    try {
      await eliminarServidor(servidor.id);
      servidores.recargar();
      vigilados.recargar();
    } catch (error) {
      alert(extraerMensajeError(error, 'Error al eliminar el servidor.'));
    }
  };

  const handleRenombrarServidor = async (servidor: Servidor) => {
    const nuevoNombre = window.prompt('Introduce el nuevo nombre para el servidor:', servidor.nombre)?.trim();
    if (!nuevoNombre || nuevoNombre === servidor.nombre) return;

    try {
      await renombrarServidor(servidor.id, nuevoNombre);
      servidores.recargar();
    } catch (error) {
      alert(extraerMensajeError(error, 'Error al renombrar el servidor.'));
    }
  };

  const handleRegenerarToken = async (servidor: Servidor) => {
    const confirmado = window.confirm(
      `¿Generar un token nuevo para "${servidor.nombre}"?\n\nEl agente que use el token actual dejará de poder enviar métricas hasta que le pongas el nuevo. El histórico se conserva.`,
    );
    if (!confirmado) return;

    try {
      const token = await regenerarToken(servidor.id);
      setTokenNuevo({ nombre: servidor.nombre, token });
    } catch (error) {
      alert(extraerMensajeError(error, 'No se pudo generar un token nuevo.'));
    }
  };

  const texto = busqueda.toLowerCase();
  const filtrados = lista.filter((srv) =>
    srv.nombre.toLowerCase().includes(texto) ||
    srv.ip_direccion.includes(busqueda) ||
    srv.estado.toLowerCase().includes(texto),
  );
  const online = lista.filter((s) => s.estado === 'Online').length;
  const vigiladosPorServidor = new Map<string, ServicioVigilado[]>();
  for (const servicio of vigilados.datos ?? []) {
    vigiladosPorServidor.set(servicio.servidor_id, [...(vigiladosPorServidor.get(servicio.servidor_id) ?? []), servicio]);
  }

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-5">
      <CabeceraPagina ruta="Infraestructura / Servidores" titulo="Servidores" descripcion="Estado, servicios y configuración de cada nodo.">
        {esAdmin && (
          <button onClick={() => setMostrarModalNuevo(true)} className="btn-primario">
            <Plus size={16} /> Añadir servidor
          </button>
        )}
      </CabeceraPagina>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="relative w-full sm:w-80">
          <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-light" aria-hidden="true" />
          <input
            type="search"
            placeholder="Buscar por nombre, IP o estado..."
            value={busqueda}
            onChange={(e) => setBusqueda(e.target.value)}
            className="input bg-surface pl-9"
            aria-label="Buscar servidor"
          />
        </div>
        <span className="font-mono text-xs text-light">
          <span className="text-ok">● {online} online</span> · <span>○ {lista.length - online} offline</span>
        </span>
      </div>

      {servidores.error ? (
        <div className="aviso-error">{extraerMensajeError(servidores.error, 'No se pudo cargar el inventario de servidores.')}</div>
      ) : null}

      <div className="panel overflow-x-auto">
        <table className="tabla">
          <thead>
            <tr>
              <th scope="col" className="!pl-4">Servidor</th>
              <th scope="col">Dirección IP</th>
              <th scope="col">Estado</th>
              <th scope="col">Servicios</th>
              <th scope="col" className="!pr-4 text-right">Acciones</th>
            </tr>
          </thead>
          <tbody>
            {servidores.cargando ? (
              <tr>
                <td colSpan={5} className="py-12 text-center text-light">
                  <Loader2 size={22} className="mx-auto mb-2 animate-spin text-main" />
                  Cargando servidores...
                </td>
              </tr>
            ) : filtrados.length === 0 ? (
              <tr>
                <td colSpan={5} className="py-12 text-center text-light">
                  {lista.length === 0
                    ? (esAdmin ? 'Todavía no hay servidores. Pulsa «Añadir servidor» para registrar el primero.' : 'Aún no tienes servidores asignados.')
                    : 'Ningún servidor coincide con la búsqueda.'}
                </td>
              </tr>
            ) : (
              filtrados.map((srv) => (
                <tr key={srv.id}>
                  <th scope="row" className="!pl-4">
                    <span className="flex items-center gap-1.5 font-medium text-title">
                      {srv.nombre}
                      {estaSilenciado(srv, ahora) && (
                        <span title="En mantenimiento: sus alertas no se notifican" className="text-warn">
                          <BellOff size={13} aria-label="Notificaciones silenciadas" />
                        </span>
                      )}
                    </span>
                    <span className="block font-mono text-[11px] text-light" title="Límites de aviso/crítico y duración de las reglas de alerta">
                      {resumenReglas(srv)}
                    </span>
                  </th>
                  <td className="font-mono text-xs">{srv.ip_direccion}</td>
                  <td><EstadoServidor estado={srv.estado} /></td>
                  <td><ResumenServicios vigilados={vigiladosPorServidor.get(srv.id) ?? []} /></td>
                  <td className="!pr-4">
                    <div className="flex items-center justify-end gap-0.5">
                      <button
                        onClick={() => setServidorServicios(srv)}
                        title={esAdmin ? 'Ver servicios y elegir cuáles vigilar' : 'Ver servicios'}
                        aria-label={`Servicios de ${srv.nombre}`}
                        className="btn-icono"
                      >
                        <ListChecks size={17} />
                      </button>
                      <button
                        onClick={() => handleDownloadPDF(srv)}
                        disabled={descargando === srv.id}
                        title="Descargar informe PDF (últimas 24 h)"
                        aria-label={`Informe PDF de ${srv.nombre}`}
                        className="btn-icono"
                      >
                        {descargando === srv.id ? <Loader2 size={17} className="animate-spin" /> : <FileText size={17} />}
                      </button>

                      {esAdmin && (
                        <>
                          <button onClick={() => handleRenombrarServidor(srv)} title="Renombrar" aria-label={`Renombrar ${srv.nombre}`} className="btn-icono">
                            <Pencil size={17} />
                          </button>
                          <button onClick={() => setServidorAsignando(srv)} title="Asignar técnicos" aria-label={`Asignar técnicos a ${srv.nombre}`} className="btn-icono">
                            <Users size={17} />
                          </button>
                          <button onClick={() => setServidorEditando(srv)} title="Reglas de alerta y mantenimiento" aria-label={`Reglas de alerta de ${srv.nombre}`} className="btn-icono">
                            <SlidersHorizontal size={17} />
                          </button>
                          <button onClick={() => handleRegenerarToken(srv)} title="Generar un token nuevo para el agente" aria-label={`Nuevo token para ${srv.nombre}`} className="btn-icono">
                            <KeyRound size={17} />
                          </button>
                          <span className="mx-1 h-5 w-px bg-border" aria-hidden="true" />
                          <button onClick={() => handleEliminarServidor(srv)} title="Eliminar servidor" aria-label={`Eliminar ${srv.nombre}`} className="btn-icono hover:!bg-danger/10 hover:!text-danger">
                            <Trash2 size={17} />
                          </button>
                        </>
                      )}
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {servidorServicios && (
        <ModalServicios
          servidorId={servidorServicios.id}
          nombreServidor={servidorServicios.nombre}
          editable={esAdmin}
          ahora={ahora}
          onClose={() => setServidorServicios(null)}
          onGuardado={vigilados.recargar}
        />
      )}

      {servidorEditando && (
        <ModalReglasAlerta
          servidor={servidorEditando}
          onClose={() => setServidorEditando(null)}
          onGuardado={servidores.recargar}
        />
      )}

      {mostrarModalNuevo && (
        <ModalNuevoServidor onClose={() => setMostrarModalNuevo(false)} onSuccess={servidores.recargar} />
      )}

      {servidorAsignando && (
        <ModalAsignarUsuarios
          servidorId={servidorAsignando.id}
          nombreServidor={servidorAsignando.nombre}
          usuariosConAcceso={servidorAsignando.usuarios_con_acceso}
          onClose={() => setServidorAsignando(null)}
          onSuccess={servidores.recargar}
        />
      )}

      {tokenNuevo && <ModalToken nombreServidor={tokenNuevo.nombre} token={tokenNuevo.token} onClose={() => setTokenNuevo(null)} />}
    </div>
  );
}
