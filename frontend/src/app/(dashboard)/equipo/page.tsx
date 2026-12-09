"use client";

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { Users, Mail, Lock, Shield, Plus, Loader2, CheckCircle2, Trash2, KeyRound } from 'lucide-react';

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
    return <div className="p-8 flex justify-center"><Loader2 className="animate-spin text-main" /></div>;
  }

  const lista = empleados.datos ?? [];

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-3xl font-bold text-title">Gestión de Equipo</h1>
        <p className="text-text mt-1">Añade o elimina miembros de la organización y gestiona sus accesos.</p>
      </header>

      {error && <div className="bg-red-500/10 border border-red-500/20 text-red-500 text-sm p-3 rounded-lg">{error}</div>}
      {exito && (
        <div className="flex items-center gap-2 bg-emerald-500/10 border border-emerald-500/20 text-emerald-500 text-sm p-3 rounded-lg">
          <CheckCircle2 size={18} />
          {exito}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* PANEL IZQUIERDO: FORMULARIO */}
        <div className="lg:col-span-1 bg-surface border border-border rounded-xl shadow-sm self-start">
          <div className="p-4 border-b border-border bg-body/30">
            <h2 className="font-semibold text-title flex items-center gap-2">
              <Plus size={18} className="text-main" />
              Nuevo Empleado
            </h2>
          </div>

          <form onSubmit={handleCrearEmpleado} className="p-6 space-y-4">
            <div>
              <label className="block text-xs font-medium text-light uppercase mb-1.5">Email</label>
              <div className="relative">
                <Mail size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-light" />
                <input
                  type="email" required value={email} onChange={(e) => setEmail(e.target.value)}
                  className="w-full bg-body border border-border rounded-lg pl-9 pr-4 py-2 text-sm text-title focus:outline-none focus:border-main transition-colors"
                  placeholder="tecnico@empresa.com"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-light uppercase mb-1.5">Contraseña temporal</label>
              <div className="relative">
                <Lock size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-light" />
                <input
                  type="password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)}
                  className="w-full bg-body border border-border rounded-lg pl-9 pr-4 py-2 text-sm text-title focus:outline-none focus:border-main transition-colors"
                  placeholder="Mínimo 8 caracteres"
                />
              </div>
              <p className="text-[11px] text-light mt-1">El empleado podrá cambiarla en Ajustes tras iniciar sesión.</p>
            </div>

            <div>
              <label className="block text-xs font-medium text-light uppercase mb-1.5">Nivel de acceso (rol)</label>
              <div className="relative">
                <Shield size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-light" />
                <select
                  value={rol} onChange={(e) => setRol(e.target.value as Rol)}
                  className="w-full bg-body border border-border rounded-lg pl-9 pr-4 py-2 text-sm text-title focus:outline-none focus:border-main transition-colors appearance-none"
                >
                  <option value="usuario">Técnico (solo ve los servidores asignados)</option>
                  <option value="admin">Administrador (control total)</option>
                </select>
              </div>
            </div>

            <button
              type="submit" disabled={guardando}
              className="w-full mt-4 flex items-center justify-center gap-2 bg-main hover:bg-opacity-90 text-white py-2 rounded-lg font-medium transition-all shadow-sm disabled:opacity-50"
            >
              {guardando ? <Loader2 size={18} className="animate-spin" /> : 'Registrar Empleado'}
            </button>
          </form>
        </div>

        {/* PANEL DERECHO: LISTA DE EQUIPO */}
        <div className="lg:col-span-2">
          <div className="bg-surface border border-border rounded-xl shadow-sm overflow-hidden">
            <div className="p-4 border-b border-border bg-body/30">
              <h2 className="font-semibold text-title flex items-center gap-2">
                <Users size={18} className="text-main" />
                Directorio de la Organización
              </h2>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-border bg-body/50 text-light text-xs uppercase tracking-wider">
                    <th className="py-3 px-6 font-semibold">Usuario</th>
                    <th className="py-3 px-6 font-semibold">Rol</th>
                    <th className="py-3 px-6 font-semibold text-right">Acciones</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border text-sm">
                  {empleados.cargando ? (
                    <tr>
                      <td colSpan={3} className="py-8 text-center"><Loader2 className="animate-spin text-main mx-auto" /></td>
                    </tr>
                  ) : lista.length === 0 ? (
                    <tr>
                      <td colSpan={3} className="py-8 text-center text-light">No hay más usuarios en la organización.</td>
                    </tr>
                  ) : (
                    lista.map((emp) => {
                      const soyYo = emp.id === usuarioActual.id;
                      return (
                        <tr key={emp.id} className="hover:bg-body/30 transition-colors">
                          <td className="py-3 px-6 font-medium text-title">
                            {emp.email} {soyYo && <span className="text-xs text-light font-normal">(tú)</span>}
                          </td>
                          <td className="py-3 px-6">
                            {emp.rol === 'admin' ? (
                              <span className="text-xs bg-amber-500/10 text-amber-500 px-2 py-1 rounded font-medium border border-amber-500/20">Administrador</span>
                            ) : (
                              <span className="text-xs bg-blue-500/10 text-blue-500 px-2 py-1 rounded font-medium border border-blue-500/20">Técnico</span>
                            )}
                          </td>
                          <td className="py-3 px-6 text-right">
                            <div className="inline-flex gap-1">
                              <button
                                onClick={() => handleRestablecerPassword(emp)}
                                disabled={soyYo}
                                title={soyYo ? 'Cambia tu contraseña en Ajustes' : 'Asignar una contraseña temporal'}
                                className="inline-flex p-2 text-light hover:text-amber-500 hover:bg-body rounded-lg transition-colors disabled:opacity-30 disabled:hover:text-light disabled:hover:bg-transparent"
                              >
                                <KeyRound size={16} />
                              </button>
                              <button
                                onClick={() => handleEliminarEmpleado(emp)}
                                disabled={soyYo}
                                title={soyYo ? 'No puedes borrarte a ti mismo' : 'Eliminar empleado'}
                                className="inline-flex p-2 text-light hover:text-red-500 hover:bg-body rounded-lg transition-colors disabled:opacity-30 disabled:hover:text-light disabled:hover:bg-transparent"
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
          </div>
        </div>
      </div>
    </div>
  );
}
