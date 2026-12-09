"use client";

import { useState } from 'react';
import { Settings, X, Save } from 'lucide-react';

import { actualizarUmbrales } from '@/services/servidorService';
import { extraerMensajeError } from '@/services/api';

interface Umbrales {
  cpu: number;
  ram: number;
  disco: number;
  red: number;
}

interface UmbralesProps {
  servidorId: string;
  nombreServidor: string;
  umbralesActuales: Umbrales;
  onClose: () => void;
  onUpdateSuccess: () => void;
}

const CAMPOS: { clave: keyof Umbrales; etiqueta: string; max?: number; step: string }[] = [
  { clave: 'cpu', etiqueta: 'CPU (%)', max: 100, step: '0.1' },
  // La RAM es ahora un % de la memoria total (antes MB absolutos)
  { clave: 'ram', etiqueta: 'RAM (%)', max: 100, step: '0.1' },
  { clave: 'disco', etiqueta: 'Disco (%)', max: 100, step: '0.1' },
  { clave: 'red', etiqueta: 'Red - Latencia (ms)', step: '1' },
];

export default function ModalUmbrales({ servidorId, nombreServidor, umbralesActuales, onClose, onUpdateSuccess }: UmbralesProps) {
  const [formData, setFormData] = useState<Umbrales>(umbralesActuales);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSaving(true);
    setError('');

    try {
      await actualizarUmbrales(servidorId, {
        umbral_cpu: formData.cpu,
        umbral_ram: formData.ram,
        umbral_disco: formData.disco,
        umbral_red: formData.red,
      });
      onUpdateSuccess();
      onClose();
    } catch (err) {
      setError(extraerMensajeError(err, 'No se pudieron guardar los umbrales.'));
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 backdrop-blur-sm flex items-center justify-center z-50 p-4">
      <div className="bg-surface rounded-xl shadow-xl w-full max-w-md border border-border overflow-hidden">
        <div className="px-6 py-4 border-b border-border flex items-center justify-between bg-body/50">
          <div className="flex items-center gap-2 text-title">
            <Settings size={20} className="text-main" />
            <h3 className="font-semibold">Configurar Umbrales</h3>
          </div>
          <button onClick={onClose} className="text-light hover:text-title transition-colors" aria-label="Cerrar">
            <X size={20} />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          <p className="text-sm text-text mb-4">
            Ajusta los límites de alerta para <span className="font-semibold text-title">{nombreServidor}</span>.
          </p>

          {error && <div className="p-3 bg-red-500/10 text-red-500 text-sm rounded-lg">{error}</div>}

          <div className="grid grid-cols-2 gap-4">
            {CAMPOS.map(({ clave, etiqueta, max, step }) => (
              <div key={clave} className="space-y-1">
                <label className="text-xs font-medium text-light">{etiqueta}</label>
                <input
                  type="number" min="1" max={max} step={step} required
                  className="w-full bg-body border border-border rounded-lg px-3 py-2 text-sm text-title focus:outline-none focus:border-main"
                  value={Number.isNaN(formData[clave]) ? '' : formData[clave]}
                  onChange={(e) => setFormData({ ...formData, [clave]: parseFloat(e.target.value) })}
                />
              </div>
            ))}
          </div>

          <div className="pt-4 flex justify-end gap-3 border-t border-border mt-6">
            <button type="button" onClick={onClose} className="px-4 py-2 text-sm font-medium text-text hover:text-title rounded-lg transition-colors">
              Cancelar
            </button>
            <button
              type="submit"
              disabled={isSaving}
              className="flex items-center gap-2 px-4 py-2 text-sm font-medium text-white bg-main hover:bg-opacity-90 rounded-lg transition-colors disabled:opacity-50"
            >
              <Save size={16} />
              {isSaving ? 'Guardando...' : 'Guardar Cambios'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
