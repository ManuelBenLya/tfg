"use client";

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { KeyRound, Loader2, Plus, Trash2 } from 'lucide-react';

import Panel, { CabeceraPagina } from '@/components/ui/Panel';
import { useCarga } from '@/hooks/useCarga';
import { extraerMensajeError } from '@/services/api';
import { crearEmpleado, eliminarEmpleado, getEmpleados, restablecerPasswordEmpleado } from '@/services/authService';
import { useUsuarioActual } from '@/services/sesion';
import type { Rol, UsuarioResumen } from '@/services/tipos';

export default function EquipoPage() {
  const router = useRouter();
  const usuarioActual = useUsuarioActual();
  const esAdmin = usuarioActual?.rol === 'admin';

  // Solo los administradores gestionan el equipo
  useEffect(() => {
    if (usuarioActual && !esAdmin) router.replace('/dashboard');
  }, [usuarioActual, esAdmin, router]);

  const empleados = useCarga(getEmpleados, 'empleados');

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [rol, setRol] = useState<Rol>('usuario');
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState('');
  const [exito, setExito] = useState('');

  const handleCrearEmpleado = async (e: React.FormEvent) => {
    e.preventDefault();
    setGuardando(true);
    setError('');
    setExito('');

    try {
      const data = await crearEmpleado({ email, password, rol });
      setExito(data.mensaje);
      setEmail('');
      setPassword('');
      setRol('usuario');
      empleados.recargar();
    } catch (err) {
      setError(extraerMensajeError(err, 'Error al crear el usuario'));
    } finally {
      setGuardando(false);
    }
  };

  const handleEliminarEmpleado = async (empleado: UsuarioResumen) => {
    if (!window.confirm(`¿Seguro que quieres revocar el acceso a ${empleado.email}?`)) return;

    try {
      await eliminarEmpleado(empleado.id);
      setExito(`Se ha eliminado a ${empleado.email}.`);
      empleados.recargar();
    } catch (err) {
      setError(extraerMensajeError(err, 'Error al eliminar el empleado'));
    }
  };

  const handleRestablecerPassword = async (empleado: UsuarioResumen) => {
    const nueva = window.prompt(
      `Nueva contraseña temporal para ${empleado.email} (mínimo 8 caracteres).\nSus sesiones abiertas se cerrarán; podrá cambiarla después en Ajustes.`,
    );
    if (nueva === null) return;
    if (nueva.length < 8) {
      setError('La contraseña temporal debe tener al menos 8 caracteres.');
      return;
    }

    setError('');
    try {
      const data = await restablecerPasswordEmpleado(empleado.id, nueva);
      setExito(data.mensaje);
    } catch (err) {
      setError(extraerMensajeError(err, 'No se pudo restablecer la contraseña.'));
    }
  };

  if (!usuarioActual || !esAdmin) {
    return <div className="flex justify-center p-8"><Loader2 className="animate-spin text-main" /></div>;
  }

  const lista = empleados.datos ?? [];

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-5">
      <CabeceraPagina ruta="Organización / Equipo" titulo="Mi equipo" descripcion="Miembros de la organización y sus accesos." />

      {error && <div className="aviso-error" role="alert">{error}</div>}
      {exito && <div className="aviso-ok" role="status">{exito}</div>}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Panel titulo="Nuevo miembro" className="self-start">
          <form onSubmit={handleCrearEmpleado} className="flex flex-col gap-4">
            <label className="flex flex-col gap-1.5">
              <span className="etiqueta">Email</span>
              <input
                type="email" required value={email} onChange={(e) => setEmail(e.target.value)}
                className="input" placeholder="tecnico@empresa.com" autoComplete="off"
              />
            </label>

            <label className="flex flex-col gap-1.5">
              <span className="etiqueta">Contraseña temporal</span>
              <input
                type="password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)}
                className="input" placeholder="Mínimo 8 caracteres" autoComplete="new-password"
              />
              <span className="text-xs text-light">Podrá cambiarla en Ajustes tras iniciar sesión.</span>
            </label>

            <label className="flex flex-col gap-1.5">
              <span className="etiqueta">Rol</span>
              <select value={rol} onChange={(e) => setRol(e.target.value as Rol)} className="input cursor-pointer">
                <option value="usuario">Técnico: solo ve los servidores asignados</option>
                <option value="admin">Administrador: control total</option>
              </select>
            </label>

            <button type="submit" disabled={guardando} className="btn-primario mt-1">
              {guardando ? <Loader2 size={16} className="animate-spin" /> : <Plus size={16} />}
              Añadir al equipo
            </button>
          </form>
        </Panel>

        <Panel titulo="Directorio" extra={<span className="font-mono text-xs text-light">{lista.length} miembros</span>} className="lg:col-span-2">
          <div className="-mx-4 -mb-4 overflow-x-auto">
            <table className="tabla">
              <thead>
                <tr>
                  <th scope="col" className="!pl-4">Usuario</th>
                  <th scope="col">Rol</th>
                  <th scope="col" className="!pr-4 text-right"><span className="sr-only">Acciones</span></th>
                </tr>
              </thead>
              <tbody>
                {empleados.cargando ? (
                  <tr><td colSpan={3} className="py-8 text-center"><Loader2 className="mx-auto animate-spin text-main" /></td></tr>
                ) : lista.length === 0 ? (
                  <tr><td colSpan={3} className="py-8 text-center text-light">No hay más usuarios en la organización.</td></tr>
                ) : (
                  lista.map((emp) => {
                    const soyYo = emp.id === usuarioActual.id;
                    return (
                      <tr key={emp.id}>
                        <th scope="row" className="!pl-4">
                          <span className="font-mono text-[13px] text-title">{emp.email}</span>
                          {soyYo && <span className="ml-2 text-xs text-light">(tú)</span>}
                        </th>
                        <td>
                          <span className={`font-mono text-[11px] uppercase tracking-[0.06em] ${emp.rol === 'admin' ? 'text-main' : 'text-light'}`}>
                            {emp.rol === 'admin' ? 'Administrador' : 'Técnico'}
                          </span>
                        </td>
                        <td className="!pr-4 text-right">
                          <div className="inline-flex gap-0.5">
                            <button
                              onClick={() => handleRestablecerPassword(emp)}
                              disabled={soyYo}
                              title={soyYo ? 'Cambia tu contraseña en Ajustes' : 'Asignar una contraseña temporal'}
                              aria-label={`Contraseña temporal para ${emp.email}`}
                              className="btn-icono"
                            >
                              <KeyRound size={16} />
                            </button>
                            <button
                              onClick={() => handleEliminarEmpleado(emp)}
                              disabled={soyYo}
                              title={soyYo ? 'No puedes borrarte a ti mismo' : 'Eliminar del equipo'}
                              aria-label={`Eliminar a ${emp.email}`}
                              className="btn-icono hover:!bg-danger/10 hover:!text-danger"
                            >
                              <Trash2 size={16} />
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </Panel>
      </div>
    </div>
  );
}
