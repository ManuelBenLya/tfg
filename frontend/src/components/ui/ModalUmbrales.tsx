"use client";

import { useState } from 'react';
import { Save, SlidersHorizontal } from 'lucide-react';

import Modal from './Modal';
import { extraerMensajeError } from '@/services/api';
import { actualizarUmbrales } from '@/services/servidorService';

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

const CAMPOS: { clave: keyof Umbrales; etiqueta: string; unidad: string; max?: number; step: string }[] = [
  { clave: 'cpu', etiqueta: 'CPU', unidad: '%', max: 100, step: '0.1' },
  // La RAM es un % de la memoria total
  { clave: 'ram', etiqueta: 'RAM', unidad: '%', max: 100, step: '0.1' },
  { clave: 'disco', etiqueta: 'Disco', unidad: '%', max: 100, step: '0.1' },
  { clave: 'red', etiqueta: 'Latencia', unidad: 'ms', step: '1' },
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
    <Modal titulo={`Umbrales · ${nombreServidor}`} icono={SlidersHorizontal} onClose={onClose}>
      <form onSubmit={handleSubmit} className="flex flex-col gap-4">
        <p className="text-sm text-text">Se crea una alerta cuando una lectura supera su límite.</p>

        {error && <div className="aviso-error" role="alert">{error}</div>}

        <div className="grid grid-cols-2 gap-3">
          {CAMPOS.map(({ clave, etiqueta, unidad, max, step }) => (
            <label key={clave} className="flex flex-col gap-1.5">
              <span className="etiqueta">{etiqueta} · {unidad}</span>
              <input
                type="number" min="1" max={max} step={step} required
                className="input font-mono"
                value={Number.isNaN(formData[clave]) ? '' : formData[clave]}
                onChange={(e) => setFormData({ ...formData, [clave]: parseFloat(e.target.value) })}
              />
            </label>
          ))}
        </div>

        <div className="mt-2 flex justify-end gap-2.5 border-t border-border pt-4">
          <button type="button" onClick={onClose} className="btn-secundario">Cancelar</button>
          <button type="submit" disabled={isSaving} className="btn-primario">
            <Save size={16} />
            {isSaving ? 'Guardando...' : 'Guardar'}
          </button>
        </div>
      </form>
    </Modal>
  );
}
