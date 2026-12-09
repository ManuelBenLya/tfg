"use client";

import { useState } from 'react';
import { Server, X, Plus, CheckCircle2, AlertCircle } from 'lucide-react';

import BloqueConfiguracionAgente from './BloqueConfiguracionAgente';
import { crearServidor } from '@/services/servidorService';
import { extraerMensajeError } from '@/services/api';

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

  return (
    <div className="fixed inset-0 bg-black/50 backdrop-blur-sm flex items-center justify-center z-50 p-4">
      <div className="bg-surface rounded-xl shadow-xl w-full max-w-md border border-border overflow-hidden">
        <div className="px-6 py-4 border-b border-border flex items-center justify-between bg-body/50">
          <div className="flex items-center gap-2 text-title">
            <Server size={20} className="text-main" />
            <h3 className="font-semibold">{tokenGenerado ? 'Servidor Registrado' : 'Añadir Nuevo Servidor'}</h3>
          </div>
          <button onClick={onClose} className="text-light hover:text-title transition-colors" aria-label="Cerrar">
            <X size={20} />
          </button>
        </div>

        {!tokenGenerado ? (
          <form onSubmit={handleSubmit} className="p-6 space-y-4">
            <p className="text-sm text-text mb-4">
              Registra un nuevo nodo para monitorizar. El sistema generará un token de acceso único para su agente.
            </p>

            {error && (
              <div className="p-3 bg-red-500/10 text-red-500 text-sm rounded-lg flex items-center gap-2">
                <AlertCircle size={16} /> {error}
              </div>
            )}

            <div className="space-y-3">
              <div>
                <label className="block text-xs font-medium text-light uppercase mb-1">Nombre del Servidor</label>
                <input
                  type="text" required maxLength={100} placeholder="Ej: SRV-Web-03"
                  className="w-full bg-body border border-border rounded-lg px-3 py-2.5 text-sm text-title focus:outline-none focus:border-main"
                  value={formData.nombre}
                  onChange={(e) => setFormData({ ...formData, nombre: e.target.value })}
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-light uppercase mb-1">
                  Dirección IP <span className="normal-case font-normal">(opcional)</span>
                </label>
                <input
                  type="text" maxLength={100}
                  placeholder="Se detectará automáticamente al conectar"
                  className="w-full bg-body border border-border rounded-lg px-3 py-2.5 text-sm text-title focus:outline-none focus:border-main"
                  value={formData.ip_direccion}
                  onChange={(e) => setFormData({ ...formData, ip_direccion: e.target.value })}
                />
              </div>
            </div>

            <div className="pt-4 flex justify-end gap-3 border-t border-border mt-6">
              <button type="button" onClick={onClose} className="px-4 py-2 text-sm font-medium text-text hover:text-title rounded-lg transition-colors">
                Cancelar
              </button>
              <button
                type="submit" disabled={isSubmitting}
                className="flex items-center gap-2 px-4 py-2 text-sm font-medium text-white bg-main hover:bg-opacity-90 rounded-lg transition-colors disabled:opacity-50"
              >
                <Plus size={16} />
                {isSubmitting ? 'Registrando...' : 'Registrar Nodo'}
              </button>
            </div>
          </form>
        ) : (
          <div className="p-6 space-y-5 text-center">
            <div className="mx-auto w-12 h-12 bg-emerald-500/10 text-emerald-500 rounded-full flex items-center justify-center">
              <CheckCircle2 size={24} />
            </div>
            <div>
              <h4 className="text-lg font-semibold text-title">¡Registro completado!</h4>
              <p className="text-sm text-text mt-1">
                En el agente, abre <strong>Configurar Agente</strong> y pega estos dos valores.
              </p>
            </div>

            <BloqueConfiguracionAgente token={tokenGenerado} />

            <button
              onClick={onClose}
              className="w-full py-2.5 text-sm font-medium text-white bg-main hover:bg-opacity-90 rounded-lg transition-colors"
            >
              Cerrar y volver al inventario
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
