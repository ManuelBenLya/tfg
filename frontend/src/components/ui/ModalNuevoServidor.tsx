"use client";

import { useState } from 'react';
import { Plus, Server } from 'lucide-react';

import BloqueConfiguracionAgente from './BloqueConfiguracionAgente';
import Modal from './Modal';
import { extraerMensajeError } from '@/services/api';
import { crearServidor } from '@/services/servidorService';

interface ModalNuevoServidorProps {
  onClose: () => void;
  onSuccess: () => void;
}

export default function ModalNuevoServidor({ onClose, onSuccess }: ModalNuevoServidorProps) {
  const [formData, setFormData] = useState({ nombre: '', ip_direccion: '' });
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [tokenGenerado, setTokenGenerado] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSubmitting(true);
    setError('');

    try {
      const data = await crearServidor({
        nombre: formData.nombre.trim(),
        ip_direccion: formData.ip_direccion.trim() || 'Pendiente de conexión',
      });
      setTokenGenerado(data.token_auth);
      onSuccess(); // Recarga la tabla de fondo
    } catch (err) {
      setError(extraerMensajeError(err, 'Error al registrar el servidor.'));
    } finally {
      setIsSubmitting(false);
    }
  };

  if (tokenGenerado) {
    return (
      <Modal titulo="Servidor registrado" icono={Server} onClose={onClose}>
        <div className="flex flex-col gap-5">
          <p className="text-sm text-text">
            Instala el agente en el servidor, abre <strong className="text-title">Configurar Agente</strong> y pega estos dos valores.
          </p>
          <BloqueConfiguracionAgente token={tokenGenerado} />
          <button onClick={onClose} className="btn-primario w-full">Volver al inventario</button>
        </div>
      </Modal>
    );
  }

  return (
    <Modal titulo="Añadir servidor" icono={Server} onClose={onClose}>
      <form onSubmit={handleSubmit} className="flex flex-col gap-4">
        <p className="text-sm text-text">
          Registra un nodo para monitorizarlo. Se generará un token único para su agente.
        </p>

        {error && <div className="aviso-error" role="alert">{error}</div>}

        <label className="flex flex-col gap-1.5">
          <span className="etiqueta">Nombre del servidor</span>
          <input
            type="text" required maxLength={100} placeholder="srv-web-03" autoFocus
            className="input"
            value={formData.nombre}
            onChange={(e) => setFormData({ ...formData, nombre: e.target.value })}
          />
        </label>

        <label className="flex flex-col gap-1.5">
          <span className="etiqueta">Dirección IP <span className="normal-case tracking-normal">(opcional)</span></span>
          <input
            type="text" maxLength={100}
            placeholder="Se detecta al conectar el agente"
            className="input font-mono"
            value={formData.ip_direccion}
            onChange={(e) => setFormData({ ...formData, ip_direccion: e.target.value })}
          />
        </label>

        <div className="mt-2 flex justify-end gap-2.5 border-t border-border pt-4">
          <button type="button" onClick={onClose} className="btn-secundario">Cancelar</button>
          <button type="submit" disabled={isSubmitting} className="btn-primario">
            <Plus size={16} />
            {isSubmitting ? 'Registrando...' : 'Registrar servidor'}
          </button>
        </div>
      </form>
    </Modal>
  );
}
