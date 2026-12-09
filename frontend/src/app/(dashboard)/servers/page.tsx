"use client";

import { useState } from 'react';
import { Server, Plus, Search, CheckCircle2, XCircle, Settings, Loader2, Users, FileText, Pencil, Trash2, KeyRound } from 'lucide-react';

import ModalAsignarUsuarios from '@/components/ui/ModalAsignarUsuarios';
import ModalNuevoServidor from '@/components/ui/ModalNuevoServidor';
import ModalToken from '@/components/ui/ModalToken';
import ModalUmbrales from '@/components/ui/ModalUmbrales';
import { useCarga } from '@/hooks/useCarga';
import { extraerMensajeError } from '@/services/api';
import {
  descargarReportePdf,
  eliminarServidor,
  getServidores,
  regenerarToken,
  renombrarServidor,
  type Servidor,
} from '@/services/servidorService';
import { useUsuarioActual } from '@/services/sesion';

const claseBoton =
  'inline-flex items-center justify-center p-2 text-light hover:bg-body border border-transparent hover:border-border rounded-lg transition-colors shadow-sm';

export default function ServersPage() {
  const usuario = useUsuarioActual();
  const esAdmin = usuario?.rol === 'admin';

  const servidores = useCarga(getServidores, 'servidores', 15000);
  const lista = servidores.datos ?? [];

  const [busqueda, setBusqueda] = useState('');
  const [servidorEditando, setServidorEditando] = useState<Servidor | null>(null);
  const [servidorAsignando, setServidorAsignando] = useState<Servidor | null>(null);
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
    if (!window.confirm(`¿Seguro que quieres eliminar "${servidor.nombre}"? Se borrarán todas sus métricas y alertas, y no se puede deshacer.`)) {
      return;
    }
    try {
      await eliminarServidor(servidor.id);
      servidores.recargar();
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

  return (
    <div className="space-y-6 relative">
      <header className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold text-title">Inventario de Servidores</h1>
          <p className="text-text mt-1">Gestión, estado y configuración de los nodos de la infraestructura.</p>
        </div>

        {esAdmin && (
          <button
            onClick={() => setMostrarModalNuevo(true)}
            className="flex items-center justify-center gap-2 bg-main hover:bg-opacity-90 text-white px-4 py-2.5 rounded-lg font-medium transition-all shadow-sm"
          >
            <Plus size={18} />
            <span>Añadir Servidor</span>
          </button>
        )}
      </header>

      <div className="bg-surface p-4 rounded-xl border border-border shadow-sm flex flex-col sm:flex-row items-center justify-between gap-4">
        <div className="relative w-full sm:w-96">
          <Search size={18} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-light" />
          <input
            type="text"
            placeholder="Buscar por nombre, IP o estado..."
            value={busqueda}
            onChange={(e) => setBusqueda(e.target.value)}
            className="w-full bg-body border border-border rounded-lg pl-10 pr-4 py-2 text-title text-sm focus:outline-none focus:border-main transition-colors"
          />
        </div>

        <div className="flex items-center gap-3 text-xs text-light">
          <span className="flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-emerald-500"></span> Online ({online})</span>
          <span className="flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-red-500"></span> Offline ({lista.length - online})</span>
        </div>
      </div>

      {servidores.error ? (
        <div className="bg-red-500/10 border border-red-500/20 text-red-500 text-sm p-3 rounded-lg">
          {extraerMensajeError(servidores.error, 'No se pudo cargar el inventario de servidores.')}
        </div>
      ) : null}

      <div className="bg-surface rounded-xl border border-border shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-border bg-body/50 text-light text-xs uppercase tracking-wider">
                <th className="py-3.5 px-6 font-semibold">Servidor / Nodo</th>
                <th className="py-3.5 px-6 font-semibold">Dirección IP</th>
                <th className="py-3.5 px-6 font-semibold">Estado</th>
                <th className="py-3.5 px-6 font-semibold text-right">Acciones</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border text-sm">
              {servidores.cargando ? (
                <tr>
                  <td colSpan={4} className="py-12 text-center text-light">
                    <div className="flex flex-col items-center justify-center gap-2">
                      <Loader2 size={24} className="animate-spin text-main" />
                      <p>Cargando inventario de servidores...</p>
                    </div>
                  </td>
                </tr>
              ) : filtrados.length === 0 ? (
                <tr>
                  <td colSpan={4} className="py-12 text-center text-light">
                    {lista.length === 0 ? 'Todavía no hay servidores registrados.' : 'No se encontraron servidores que coincidan con la búsqueda.'}
                  </td>
                </tr>
              ) : (
                filtrados.map((srv) => (
                  <tr key={srv.id} className="hover:bg-body/30 transition-colors">
                    <td className="py-4 px-6 font-medium text-title">
                      <div className="flex items-center gap-3">
                        <div className="p-2 bg-body rounded-lg border border-border text-main">
                          <Server size={18} />
                        </div>
                        <div>
                          <p>{srv.nombre}</p>
                          <span className="text-xs text-light font-normal">
                            Umbrales: CPU {srv.umbral_cpu ?? 90}% · RAM {srv.umbral_ram ?? 90}% · Disco {srv.umbral_disco ?? 90}% · Red {srv.umbral_red ?? 500} ms
                          </span>
                        </div>
                      </div>
                    </td>
                    <td className="py-4 px-6 text-text font-mono text-xs">{srv.ip_direccion}</td>
                    <td className="py-4 px-6">
                      {srv.estado.toLowerCase() === 'online' ? (
                        <span className="inline-flex items-center gap-1.5 text-emerald-500 bg-emerald-500/10 px-2.5 py-1 rounded-full text-xs font-medium">
                          <CheckCircle2 size={14} /> Online
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1.5 text-red-500 bg-red-500/10 px-2.5 py-1 rounded-full text-xs font-medium">
                          <XCircle size={14} /> Offline
                        </span>
                      )}
                    </td>
                    <td className="py-4 px-6 text-right">
                      <div className="flex items-center justify-end gap-2">
                        <button
                          onClick={() => handleDownloadPDF(srv)}
                          disabled={descargando === srv.id}
                          title="Descargar informe PDF (últimas 24 h)"
                          className={`${claseBoton} hover:text-emerald-500 disabled:opacity-50`}
                        >
                          {descargando === srv.id ? <Loader2 size={18} className="animate-spin" /> : <FileText size={18} />}
                        </button>

                        {esAdmin ? (
                          <>
                            <button onClick={() => handleRenombrarServidor(srv)} title="Renombrar servidor" className={`${claseBoton} hover:text-title`}>
                              <Pencil size={18} />
                            </button>
                            <button onClick={() => setServidorAsignando(srv)} title="Asignar técnicos" className={`${claseBoton} hover:text-blue-500`}>
                              <Users size={18} />
                            </button>
                            <button onClick={() => setServidorEditando(srv)} title="Configurar umbrales" className={`${claseBoton} hover:text-main`}>
                              <Settings size={18} />
                            </button>
                            <button onClick={() => handleRegenerarToken(srv)} title="Generar un token nuevo para el agente" className={`${claseBoton} hover:text-amber-500`}>
                              <KeyRound size={18} />
                            </button>

                            <div className="w-px h-5 bg-border mx-1"></div>

                            <button onClick={() => handleEliminarServidor(srv)} title="Eliminar servidor" className={`${claseBoton} hover:text-red-500`}>
                              <Trash2 size={18} />
                            </button>
                          </>
                        ) : (
                          <span className="text-xs text-light italic bg-body px-2 py-1 rounded">Solo lectura</span>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {servidorEditando && (
        <ModalUmbrales
          servidorId={servidorEditando.id}
          nombreServidor={servidorEditando.nombre}
          umbralesActuales={{
            cpu: servidorEditando.umbral_cpu ?? 90,
            ram: servidorEditando.umbral_ram ?? 90,
            disco: servidorEditando.umbral_disco ?? 90,
            red: servidorEditando.umbral_red ?? 500,
          }}
          onClose={() => setServidorEditando(null)}
          onUpdateSuccess={servidores.recargar}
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
