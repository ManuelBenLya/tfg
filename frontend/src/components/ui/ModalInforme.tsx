"use client";

import { useState } from 'react';
import { Check, Download, FileText, Loader2 } from 'lucide-react';

import Modal from './Modal';
import { extraerMensajeError } from '@/services/api';
import { descargarInformeGeneral, descargarReportePdf, type PeriodoInforme } from '@/services/servidorService';

const PERIODOS: { valor: PeriodoInforme; texto: string; detalle: string }[] = [
  { valor: '24h', texto: '24 horas', detalle: 'Medias de 10 min' },
  { valor: '7d', texto: '7 días', detalle: 'Medias de 1 h' },
  { valor: '30d', texto: '30 días', detalle: 'Medias de 6 h' },
];

const CONTENIDO_SERVIDOR = [
  'Diagnóstico con recomendaciones',
  'CPU, RAM, disco y latencia: media, p95 y máximo, con gráficas',
  'Disponibilidad y cortes en la recepción de datos',
  'Alertas del periodo y servicios vigilados',
];
const CONTENIDO_GENERAL = [
  'Resumen de la infraestructura y servidores que necesitan atención',
  'Estado, disponibilidad y recursos de cada servidor',
  'Alertas del periodo de todos los servidores',
  'Servicios vigilados con incidencias',
];

/**
 * Elige el periodo y descarga el informe PDF de un servidor o, sin servidor, el general de
 * todos los que ve el usuario.
 */
export default function ModalInforme({
  servidor,
  totalServidores,
  onClose,
}: {
  servidor?: { id: string; nombre: string };
  totalServidores?: number;
  onClose: () => void;
}) {
  const [periodo, setPeriodo] = useState<PeriodoInforme>('7d');
  const [generando, setGenerando] = useState(false);
  const [error, setError] = useState('');

  const descargar = async () => {
    setGenerando(true);
    setError('');
    try {
      await (servidor ? descargarReportePdf(servidor.id, periodo) : descargarInformeGeneral(periodo));
      onClose();
    } catch (err) {
      setError(extraerMensajeError(err, 'No se pudo generar el informe. Inténtalo de nuevo.'));
    } finally {
      setGenerando(false);
    }
  };

  const contenido = servidor ? CONTENIDO_SERVIDOR : CONTENIDO_GENERAL;

  return (
    <Modal titulo={servidor ? 'Informe del servidor' : 'Informe general'} icono={FileText} onClose={generando ? () => {} : onClose}>
      <div className="flex flex-col gap-4">
        <p className="text-sm text-text">
          {servidor ? (
            <>Informe PDF de <span className="font-semibold text-title">{servidor.nombre}</span>.</>
          ) : (
            <>
              Informe PDF de{' '}
              {totalServidores === undefined
                ? 'todos los servidores que puedes ver'
                : `${totalServidores === 1 ? 'tu servidor' : `tus ${totalServidores} servidores`}`}
              , ordenados de peor a mejor estado.
            </>
          )}
        </p>

        <fieldset className="flex flex-col gap-2" disabled={generando}>
          <legend className="mb-2 font-mono text-[11px] uppercase tracking-[0.06em] text-light">Periodo</legend>
          <div className="grid grid-cols-3 gap-2">
            {PERIODOS.map(({ valor, texto, detalle }) => {
              const elegido = periodo === valor;
              return (
                <label
                  key={valor}
                  className={`flex cursor-pointer flex-col gap-0.5 rounded border px-3 py-2.5 transition-colors has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-main/60 ${
                    elegido ? 'border-main bg-main/10' : 'border-border hover:bg-raised'
                  }`}
                >
                  <input
                    type="radio" name="periodo-informe" value={valor} checked={elegido}
                    onChange={() => setPeriodo(valor)} className="sr-only"
                  />
                  <span className={`text-sm font-semibold ${elegido ? 'text-main' : 'text-title'}`}>{texto}</span>
                  <span className="text-[11px] leading-tight text-light">{detalle}</span>
                </label>
              );
            })}
          </div>
        </fieldset>

        <div className="rounded border border-border bg-raised/40 px-3 py-2.5">
          <span className="font-mono text-[11px] uppercase tracking-[0.06em] text-light">Incluye</span>
          <ul className="mt-1.5 flex flex-col gap-1 text-xs text-text">
            {contenido.map((linea) => (
              <li key={linea} className="flex gap-2">
                <Check size={14} className="mt-px shrink-0 text-ok" aria-hidden="true" />
                {linea}
              </li>
            ))}
          </ul>
        </div>

        {error && <div className="aviso-error" role="alert">{error}</div>}

        <div className="flex justify-end gap-2.5 border-t border-border pt-4">
          <button type="button" onClick={onClose} disabled={generando} className="btn-secundario">Cancelar</button>
          <button type="button" onClick={descargar} disabled={generando} className="btn-primario">
            {generando ? <Loader2 size={16} className="animate-spin" /> : <Download size={16} />}
            {generando ? 'Generando…' : 'Descargar PDF'}
          </button>
        </div>
      </div>
    </Modal>
  );
}
