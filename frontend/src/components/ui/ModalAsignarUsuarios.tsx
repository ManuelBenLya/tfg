"use client";

import { useState } from 'react';
import { X, Users, Loader2, Check } from 'lucide-react';

import { useCarga } from '@/hooks/useCarga';
import { extraerMensajeError } from '@/services/api';
import { getEmpleados } from '@/services/authService';
import { asignarUsuariosServidor } from '@/services/servidorService';
import type { UsuarioResumen } from '@/services/tipos';

interface ModalAsignarUsuariosProps {
  servidorId: string;
  nombreServidor: string;
  usuariosConAcceso: UsuarioResumen[];
  onClose: () => void;
  onSuccess: () => void;
}

export default function ModalAsignarUsuarios({ servidorId, nombreServidor, usuariosConAcceso, onClose, onSuccess }: ModalAsignarUsuariosProps) {
  // Los administradores ven todos los servidores de la empresa: solo se asignan técnicos
  const tecnicos = useCarga(async () => (await getEmpleados()).filter((emp) => emp.rol !== 'admin'), `tecnicos|${servidorId}`);
  const [seleccionados, setSeleccionados] = useState<string[]>(usuariosConAcceso.map((u) => u.id));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const toggleUsuario = (id: string) => {
    setSeleccionados((prev) => (prev.includes(id) ? prev.filter((uid) => uid !== id) : [...prev, id]));
  };

  const handleGuardar = async () => {
    setSaving(true);
    setError('');
    try {
      // Se conservan los admins que ya estuvieran asignados (reciben notificaciones de ese servidor)
      const admins = usuariosConAcceso.filter((u) => u.rol === 'admin').map((u) => u.id);
      await asignarUsuariosServidor(servidorId, Array.from(new Set([...admins, ...seleccionados])));
      onSuccess();
      onClose();
    } catch (err) {
      setError(extraerMensajeError(err, 'No se pudo guardar la asignación.'));
    } finally {
      setSaving(false);
    }
  };

  const lista = tecnicos.datos ?? [];

  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50 p-4">
      <div className="bg-surface w-full max-w-md rounded-2xl shadow-xl border border-border overflow-hidden">
        <div className="flex justify-between items-center p-5 border-b border-border bg-body/50">
          <div>
            <h2 className="text-lg font-bold text-title flex items-center gap-2">
              <Users size={20} className="text-main" />
              Asignar Accesos
            </h2>
            <p className="text-xs text-light mt-1">Servidor: <span className="font-mono text-text">{nombreServidor}</span></p>
          </div>
          <button onClick={onClose} className="text-light hover:text-red-500 transition-colors" aria-label="Cerrar">
            <X size={24} />
          </button>
        </div>

        <div className="p-6 max-h-[60vh] overflow-y-auto space-y-3">
          <p className="text-xs text-light">Los administradores ven todos los servidores de la empresa; aquí eliges qué técnicos pueden ver este.</p>
          {error && <div className="p-3 bg-red-500/10 text-red-500 text-sm rounded-lg">{error}</div>}
          {tecnicos.cargando ? (
            <div className="flex justify-center py-8"><Loader2 className="animate-spin text-main" /></div>
          ) : lista.length === 0 ? (
            <p className="text-sm text-light text-center py-6">No hay técnicos en tu equipo. Puedes crearlos en «Mi Equipo».</p>
          ) : (
            lista.map((emp) => {
              const marcado = seleccionados.includes(emp.id);
              return (
                <label
                  key={emp.id}
                  className={`flex items-center justify-between p-3 rounded-xl border cursor-pointer transition-all ${
                    marcado ? 'border-main bg-main/5' : 'border-border hover:border-light bg-body/30'
                  }`}
                >
                  <div>
                    <p className="font-medium text-title text-sm">{emp.email}</p>
                    <p className="text-xs text-light uppercase tracking-wider mt-0.5">Técnico</p>
                  </div>
                  <div className={`w-5 h-5 rounded flex items-center justify-center border ${marcado ? 'bg-main border-main text-white' : 'border-light/50 text-transparent'}`}>
                    <Check size={14} />
                  </div>
                  <input type="checkbox" className="hidden" checked={marcado} onChange={() => toggleUsuario(emp.id)} />
                </label>
              );
            })
          )}
        </div>

        <div className="p-5 border-t border-border bg-body/50 flex justify-end gap-3">
          <button onClick={onClose} className="px-4 py-2 text-sm font-medium text-text hover:text-title">
            Cancelar
          </button>
          <button
            onClick={handleGuardar}
            disabled={saving}
            className="flex items-center gap-2 px-6 py-2 bg-main text-white rounded-lg font-medium shadow-sm hover:bg-opacity-90 disabled:opacity-50"
          >
            {saving ? <Loader2 size={16} className="animate-spin" /> : 'Guardar Accesos'}
          </button>
        </div>
      </div>
    </div>
  );
}
