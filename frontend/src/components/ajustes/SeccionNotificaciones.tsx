"use client";

import { useState } from 'react';
import { Bell, Mail, MessageSquare, Save } from 'lucide-react';

import { Aviso, Campo, Seccion, claseBotonPrincipal, claseInput } from './Seccion';
import { extraerMensajeError } from '@/services/api';
import { actualizarAjustes } from '@/services/authService';
import type { Usuario } from '@/services/tipos';

/** Recibe los datos ya cargados: así el formulario se inicializa sin efectos. */
export default function SeccionNotificaciones({ usuario }: { usuario: Usuario }) {
  const [email, setEmail] = useState(usuario.recibir_alertas_email !== false);
  const [discord, setDiscord] = useState(usuario.discord_webhook ?? '');
  const [slack, setSlack] = useState(usuario.slack_webhook ?? '');
  const [guardando, setGuardando] = useState(false);
  const [aviso, setAviso] = useState<{ tipo: 'ok' | 'error'; texto: string }>({ tipo: 'ok', texto: '' });

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setGuardando(true);
    setAviso({ tipo: 'ok', texto: '' });
    try {
      await actualizarAjustes({ discord_webhook: discord, slack_webhook: slack, recibir_alertas_email: email });
      setAviso({ tipo: 'ok', texto: 'Preferencias de notificación guardadas.' });
    } catch (err) {
      setAviso({ tipo: 'error', texto: extraerMensajeError(err, 'No se pudieron guardar las preferencias.') });
    } finally {
      setGuardando(false);
    }
  };

  return (
    <Seccion icono={Bell} titulo="Integraciones y Alertas" subtitulo="Dónde quieres recibir los avisos cuando un servidor supere sus umbrales.">
      <form onSubmit={handleSubmit} className="space-y-6">
        <div className="p-4 bg-body border border-border rounded-lg flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <Mail className="text-light mt-0.5" size={20} />
            <div>
              <p className="text-title font-medium text-sm">Notificaciones por correo</p>
              <p className="text-xs text-light mt-0.5">Recibe un correo cuando se genere una alerta en tus servidores.</p>
            </div>
          </div>
          <label className="relative inline-flex items-center cursor-pointer">
            <input type="checkbox" className="sr-only peer" checked={email} onChange={(e) => setEmail(e.target.checked)} />
            <div className="w-11 h-6 bg-gray-200 peer-focus:outline-none rounded-full peer dark:bg-slate-700 peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all dark:border-gray-600 peer-checked:bg-main"></div>
          </label>
        </div>

        <Campo etiqueta="Webhook de Discord" ayuda="Déjalo vacío para no recibir avisos por Discord.">
          <div className="relative">
            <MessageSquare size={14} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-light" />
            <input type="text" placeholder="https://discord.com/api/webhooks/..." value={discord} onChange={(e) => setDiscord(e.target.value)} className={`${claseInput} pl-9 font-mono`} />
          </div>
        </Campo>

        <Campo etiqueta="Webhook de Slack" ayuda="Déjalo vacío para no recibir avisos por Slack.">
          <div className="relative">
            <MessageSquare size={14} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-light" />
            <input type="text" placeholder="https://hooks.slack.com/services/..." value={slack} onChange={(e) => setSlack(e.target.value)} className={`${claseInput} pl-9 font-mono`} />
          </div>
        </Campo>

        <Aviso tipo={aviso.tipo} texto={aviso.texto} />
        <button type="submit" disabled={guardando} className={claseBotonPrincipal}>
          <Save size={16} />
          {guardando ? 'Guardando...' : 'Guardar notificaciones'}
        </button>
      </form>
    </Seccion>
  );
}
