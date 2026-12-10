"use client";

import { useState } from 'react';
import { Loader2, Users } from 'lucide-react';

import Casilla from './Casilla';
import Modal from './Modal';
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
    <Modal titulo={`Accesos · ${nombreServidor}`} icono={Users} onClose={onClose}>
      <div className="flex flex-col gap-4">
        <p className="text-sm text-text">Los administradores ven todos los servidores de la empresa; aquí eliges qué técnicos pueden ver este.</p>
        {error && <div className="aviso-error" role="alert">{error}</div>}

        {tecnicos.cargando ? (
          <div className="flex justify-center py-8"><Loader2 className="animate-spin text-main" /></div>
        ) : lista.length === 0 ? (
          <p className="py-6 text-center text-sm text-light">No hay técnicos en tu equipo. Puedes crearlos en «Mi equipo».</p>
        ) : (
          <ul className="flex max-h-[45vh] flex-col overflow-y-auto rounded border border-border">
            {lista.map((emp) => (
              <li key={emp.id} className="border-b border-border last:border-b-0">
                <Casilla marcada={seleccionados.includes(emp.id)} onChange={() => toggleUsuario(emp.id)} className="px-3 py-2.5 hover:bg-raised/50">
                  <span className="min-w-0 flex-1 truncate font-mono text-[13px] text-title">{emp.email}</span>
                  <span className="etiqueta">Técnico</span>
                </Casilla>
              </li>
            ))}
          </ul>
        )}

        <div className="flex justify-end gap-2.5 border-t border-border pt-4">
          <button onClick={onClose} className="btn-secundario">Cancelar</button>
          <button onClick={handleGuardar} disabled={saving || tecnicos.cargando} className="btn-primario">
            {saving && <Loader2 size={16} className="animate-spin" />}
            Guardar accesos
          </button>
        </div>
      </div>
    </Modal>
  );
}
