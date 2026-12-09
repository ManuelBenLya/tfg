import { Download, ExternalLink, Monitor, Terminal } from 'lucide-react';

import { Seccion } from './Seccion';
import { URL_CODIGO_AGENTE, URL_METRICAS_AGENTE } from '@/config';

/**
 * Instrucciones de instalación del agente. Sustituye a los antiguos botones de descarga,
 * que apuntaban a ejecutables que no estaban publicados (daban error 404).
 */
export default function SeccionAgente() {
  return (
    <Seccion icono={Download} titulo="Despliegue del Agente" subtitulo="Instala el agente en cada servidor que quieras monitorizar.">
      <ol className="list-decimal list-inside space-y-2 text-sm text-text">
        <li>En <strong>Servidores → Añadir Servidor</strong> registra la máquina y copia su token.</li>
        <li>
          Descarga el agente desde{' '}
          <a href={URL_CODIGO_AGENTE} target="_blank" rel="noreferrer" className="text-main hover:underline inline-flex items-center gap-1">
            el repositorio <ExternalLink size={12} />
          </a>{' '}
          (allí están las instrucciones completas y cómo generar un ejecutable).
        </li>
        <li>
          En <strong>Configurar Agente</strong> pega esta URL y el token:
          <code className="block mt-1.5 bg-body border border-border rounded-lg px-3 py-2 font-mono text-xs text-title break-all">{URL_METRICAS_AGENTE}</code>
        </li>
      </ol>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="bg-body border border-border rounded-lg p-4 space-y-2">
          <p className="text-sm font-semibold text-title flex items-center gap-2"><Monitor size={16} /> Con escritorio (Windows / Linux)</p>
          <code className="block font-mono text-[11px] text-text whitespace-pre-wrap">{'pip install -r requirements.txt\npython agente.py'}</code>
          <p className="text-[11px] text-light">Se maneja desde el icono de la bandeja del sistema.</p>
        </div>
        <div className="bg-body border border-border rounded-lg p-4 space-y-2">
          <p className="text-sm font-semibold text-title flex items-center gap-2"><Terminal size={16} /> Servidor sin escritorio</p>
          <code className="block font-mono text-[11px] text-text whitespace-pre-wrap">{`pip install psutil requests\npython agente.py --sin-interfaz \\\n  --url ${URL_METRICAS_AGENTE} \\\n  --token TU_TOKEN`}</code>
          <p className="text-[11px] text-light">Puede instalarse como servicio de systemd (ver README del agente).</p>
        </div>
      </div>
    </Seccion>
  );
}
