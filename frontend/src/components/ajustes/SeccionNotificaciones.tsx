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
    <Seccion icono={Bell} titulo="Notificaciones" subtitulo="Dónde recibir los avisos cuando se abre, empeora o se resuelve una alerta de tus servidores.">
      <form onSubmit={handleSubmit} className="flex flex-col gap-4">
        <div className="flex flex-col justify-between gap-4 rounded border border-border bg-body p-3.5 sm:flex-row sm:items-center">
          <div className="flex items-start gap-3">
            <Mail className="mt-0.5 text-light" size={18} aria-hidden="true" />
            <div>
              <p className="text-title font-medium text-sm">Notificaciones por correo</p>
              <p className="text-xs text-light mt-0.5">Recibe un correo cuando se abra, empeore o se resuelva una alerta en tus servidores.</p>
            </div>
          </div>
          <label className="relative inline-flex items-center cursor-pointer">
            <input type="checkbox" className="sr-only peer" checked={email} onChange={(e) => setEmail(e.target.checked)} />
            <span className="sr-only">Notificaciones por correo</span>
            <div aria-hidden="true" className="relative h-5 w-9 rounded-full border border-border bg-raised transition-colors after:absolute after:left-[2px] after:top-[2px] after:h-3.5 after:w-3.5 after:rounded-full after:bg-light after:transition-all after:content-[''] peer-checked:border-main peer-checked:bg-main peer-checked:after:translate-x-4 peer-checked:after:bg-on-main peer-focus-visible:ring-2 peer-focus-visible:ring-main/50"></div>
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
