import { Download, ExternalLink, Monitor, Terminal } from 'lucide-react';

import { Seccion } from './Seccion';
import { URL_CODIGO_AGENTE, URL_METRICAS_AGENTE } from '@/config';

/**
 * Instrucciones de instalación del agente. Sustituye a los antiguos botones de descarga,
 * que apuntaban a ejecutables que no estaban publicados (daban error 404).
 */
export default function SeccionAgente() {
  return (
    <Seccion icono={Download} titulo="Agente" subtitulo="Instálalo en cada servidor que quieras monitorizar. Envía métricas cada 5 s y la lista de servicios cada minuto.">
      <ol className="list-inside list-decimal space-y-2 text-sm text-text">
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
          <code className="mt-1.5 block break-all rounded border border-border bg-body px-3 py-2 font-mono text-xs text-title">{URL_METRICAS_AGENTE}</code>
        </li>
      </ol>

      <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
        <div className="flex flex-col gap-2 rounded border border-border bg-body p-3.5">
          <p className="flex items-center gap-2 text-sm font-medium text-title"><Monitor size={15} className="text-main" aria-hidden="true" /> Con escritorio (Windows / Linux)</p>
          <code className="block whitespace-pre-wrap font-mono text-xs text-text">{'pip install -r requirements.txt\npython agente.py'}</code>
          <p className="text-xs text-light">Se maneja desde el icono de la bandeja del sistema.</p>
        </div>
        <div className="flex flex-col gap-2 rounded border border-border bg-body p-3.5">
          <p className="flex items-center gap-2 text-sm font-medium text-title"><Terminal size={15} className="text-main" aria-hidden="true" /> Servidor sin escritorio</p>
          <code className="block whitespace-pre-wrap font-mono text-xs text-text">{`pip install psutil requests\npython agente.py --sin-interfaz \\\n  --url ${URL_METRICAS_AGENTE} \\\n  --token TU_TOKEN`}</code>
          <p className="text-xs text-light">Puede instalarse como servicio de systemd (ver README del agente). Con <code className="font-mono text-text">--sin-servicios</code> no envía la lista de servicios.</p>
        </div>
      </div>
    </Seccion>
  );
}
