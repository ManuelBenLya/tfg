"use client";

import { useState } from 'react';
import { BellOff, Save, SlidersHorizontal } from 'lucide-react';

import Casilla from './Casilla';
import Modal from './Modal';
import { extraerMensajeError } from '@/services/api';
import { formatoFechaHora } from '@/services/formato';
import { actualizarReglasAlerta, silenciarServidor, type ReglasAlerta, type Servidor } from '@/services/servidorService';

type Metrica = 'cpu' | 'ram' | 'disco' | 'red';

const METRICAS: { clave: Metrica; etiqueta: string; unidad: string; max?: number; step: string; aviso: number; critico: number }[] = [
  { clave: 'cpu', etiqueta: 'CPU', unidad: '%', max: 100, step: '0.1', aviso: 80, critico: 95 },
  // La RAM es un % de la memoria total
  { clave: 'ram', etiqueta: 'RAM', unidad: '%', max: 100, step: '0.1', aviso: 85, critico: 95 },
  { clave: 'disco', etiqueta: 'Disco', unidad: '%', max: 100, step: '0.1', aviso: 85, critico: 95 },
  { clave: 'red', etiqueta: 'Latencia', unidad: 'ms', step: '1', aviso: 300, critico: 1000 },
];

const SILENCIOS = [
  { minutos: 60, texto: '1 h' },
  { minutos: 240, texto: '4 h' },
  { minutos: 1440, texto: '24 h' },
];

export function reglasDe(servidor: Servidor): ReglasAlerta {
  const reglas = { alerta_duracion_min: servidor.alerta_duracion_min ?? 5, alerta_desconexion: servidor.alerta_desconexion ?? true } as ReglasAlerta;
  for (const { clave, aviso, critico } of METRICAS) {
    reglas[`aviso_${clave}`] = servidor[`aviso_${clave}`] ?? aviso;
    reglas[`umbral_${clave}`] = servidor[`umbral_${clave}`] ?? critico;
  }
  return reglas;
}

/** Texto corto de las reglas para las tablas: "CPU 80/95 % · RAM 85/95 % · disco 85/95 % · red 300/1000 ms · 5 min". */
export function resumenReglas(servidor: Servidor) {
  const reglas = reglasDe(servidor);
  const partes = METRICAS.map(({ clave, etiqueta, unidad }) =>
    `${clave === 'cpu' || clave === 'ram' ? etiqueta : etiqueta.toLowerCase()} ${reglas[`aviso_${clave}`]}/${reglas[`umbral_${clave}`]} ${unidad}`);
  return `${partes.join(' · ')} · ${reglas.alerta_duracion_min} min`;
}

export const estaSilenciado = (servidor: Servidor, ahora = Date.now()) =>
  !!servidor.silenciado_hasta && new Date(servidor.silenciado_hasta).getTime() > ahora;

interface Props {
  servidor: Servidor;
  onClose: () => void;
  onGuardado: () => void;
}

export default function ModalReglasAlerta({ servidor, onClose, onGuardado }: Props) {
  const [reglas, setReglas] = useState<ReglasAlerta>(() => reglasDe(servidor));
  const [silenciadoHasta, setSilenciadoHasta] = useState(() => (estaSilenciado(servidor) ? servidor.silenciado_hasta : null));
  const [guardando, setGuardando] = useState(false);
  const [silenciando, setSilenciando] = useState(false);
  const [error, setError] = useState('');

  const cambiar = (campo: keyof ReglasAlerta, valor: number | boolean) => setReglas({ ...reglas, [campo]: valor });
  const numero = (valor: number) => (Number.isNaN(valor) ? '' : valor);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const mal = METRICAS.find(({ clave }) => reglas[`aviso_${clave}`] > reglas[`umbral_${clave}`]);
    if (mal) {
      setError(`El límite de aviso de ${mal.etiqueta} no puede ser mayor que el crítico.`);
      return;
    }
    setGuardando(true);
    setError('');
    try {
      await actualizarReglasAlerta(servidor.id, reglas);
      onGuardado();
      onClose();
    } catch (err) {
      setError(extraerMensajeError(err, 'No se pudieron guardar las reglas de alerta.'));
    } finally {
      setGuardando(false);
    }
  };

  const silenciar = async (minutos: number) => {
    setSilenciando(true);
    setError('');
    try {
      const { silenciado_hasta } = await silenciarServidor(servidor.id, minutos);
      setSilenciadoHasta(silenciado_hasta);
      onGuardado();
    } catch (err) {
      setError(extraerMensajeError(err, 'No se pudo cambiar el silencio del servidor.'));
    } finally {
      setSilenciando(false);
    }
  };

  return (
    <Modal titulo={`Reglas de alerta · ${servidor.nombre}`} icono={SlidersHorizontal} onClose={onClose} ancho="max-w-lg">
      <form onSubmit={handleSubmit} className="flex flex-col gap-5 overflow-y-auto">
        {error && <div className="aviso-error" role="alert">{error}</div>}

        <section className="flex flex-col gap-2">
          <h3 className="etiqueta">Límites</h3>
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left">
                <th scope="col" className="pb-1.5 font-normal"><span className="sr-only">Métrica</span></th>
                <th scope="col" className="pb-1.5 pl-2 font-mono text-[11px] font-medium uppercase tracking-[0.06em] text-warn">Aviso</th>
                <th scope="col" className="pb-1.5 pl-2 font-mono text-[11px] font-medium uppercase tracking-[0.06em] text-danger">Crítico</th>
              </tr>
            </thead>
            <tbody>
              {METRICAS.map(({ clave, etiqueta, unidad, max, step }) => (
                <tr key={clave}>
                  <th scope="row" className="py-1 pr-2 text-left font-normal text-text">
                    {etiqueta} <span className="font-mono text-xs text-light">{unidad}</span>
                  </th>
                  {(['aviso', 'umbral'] as const).map((nivel) => (
                    <td key={nivel} className="py-1 pl-2">
                      <input
                        type="number" min="1" max={max} step={step} required
                        aria-label={`${etiqueta}: límite ${nivel === 'aviso' ? 'de aviso' : 'crítico'} (${unidad})`}
                        className="input font-mono"
                        value={numero(reglas[`${nivel}_${clave}`])}
                        onChange={(e) => cambiar(`${nivel}_${clave}`, parseFloat(e.target.value))}
                      />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </section>

        <label className="flex flex-col gap-1.5">
          <span className="etiqueta">Duración · min</span>
          <input
            type="number" min="1" max="60" step="1" required
            className="input w-28 font-mono"
            value={numero(reglas.alerta_duracion_min)}
            onChange={(e) => cambiar('alerta_duracion_min', parseInt(e.target.value, 10))}
          />
          <span className="text-xs text-light">
            Una métrica alerta cuando supera su límite durante este tiempo (al menos el 90 % de las lecturas) y la
            alerta se resuelve sola cuando pasa el mismo tiempo por debajo. Un pico suelto no alerta.
          </span>
        </label>

        <Casilla marcada={reglas.alerta_desconexion} onChange={() => cambiar('alerta_desconexion', !reglas.alerta_desconexion)} className="!items-start">
          <span className="text-sm text-text">
            Alerta crítica si el agente deja de enviar datos más de 2 minutos
            <span className="block text-xs text-light">Desactívala en equipos que se apagan a diario.</span>
          </span>
        </Casilla>

        <section className="flex flex-col gap-2 border-t border-border pt-4">
          <h3 className="etiqueta flex items-center gap-1.5"><BellOff size={12} aria-hidden="true" /> Mantenimiento</h3>
          {silenciadoHasta ? (
            <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
              <span className="text-warn">Notificaciones silenciadas hasta {formatoFechaHora(silenciadoHasta)}</span>
              <button type="button" onClick={() => silenciar(0)} disabled={silenciando} className="btn-secundario px-2.5 py-1 text-xs">
                Quitar silencio
              </button>
            </div>
          ) : (
            <div className="flex flex-wrap items-center gap-2 text-sm text-text">
              <span>Silenciar las notificaciones durante</span>
              {SILENCIOS.map(({ minutos, texto }) => (
                <button key={minutos} type="button" onClick={() => silenciar(minutos)} disabled={silenciando} className="btn-secundario px-2.5 py-1 text-xs">
                  {texto}
                </button>
              ))}
            </div>
          )}
          <span className="text-xs text-light">Las alertas se siguen registrando; solo dejan de enviarse avisos. Se aplica al momento.</span>
        </section>

        <div className="flex justify-end gap-2.5 border-t border-border pt-4">
          <button type="button" onClick={onClose} className="btn-secundario">Cancelar</button>
          <button type="submit" disabled={guardando} className="btn-primario">
            <Save size={16} />
            {guardando ? 'Guardando...' : 'Guardar'}
          </button>
        </div>
      </form>
    </Modal>
  );
}
