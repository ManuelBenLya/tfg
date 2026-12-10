"use client";

import { useState } from 'react';
import { Save, Send, Server } from 'lucide-react';

import { Aviso, Campo, Seccion, claseBotonPrincipal, claseBotonSecundario, claseInput } from './Seccion';
import { extraerMensajeError } from '@/services/api';
import { guardarSmtpEmpresa, probarSmtpEmpresa } from '@/services/authService';
import type { ConfiguracionSmtp } from '@/services/tipos';

/** Configuración del servidor de correo propio de la empresa (solo administradores). */
export default function SeccionSmtp({ inicial }: { inicial: ConfiguracionSmtp }) {
  const [host, setHost] = useState(inicial.smtp_host ?? '');
  const [puerto, setPuerto] = useState(inicial.smtp_port ? String(inicial.smtp_port) : '587');
  const [usuario, setUsuario] = useState(inicial.smtp_user ?? '');
  const [password, setPassword] = useState('');
  const [remitente, setRemitente] = useState(inicial.smtp_from ?? '');
  const [tienePassword, setTienePassword] = useState(inicial.has_password);
  const [ocupado, setOcupado] = useState(false);
  const [aviso, setAviso] = useState<{ tipo: 'ok' | 'error'; texto: string }>({ tipo: 'ok', texto: '' });

  const handleGuardar = async (e: React.FormEvent) => {
    e.preventDefault();
    setOcupado(true);
    setAviso({ tipo: 'ok', texto: '' });
    try {
      const data = await guardarSmtpEmpresa({
        smtp_host: host,
        smtp_port: host ? Number(puerto) || null : null,
        smtp_user: usuario,
        smtp_password: password,
        smtp_from: remitente,
      });
      setTienePassword(host ? tienePassword || Boolean(password) : false);
      setPassword('');
      setAviso({ tipo: 'ok', texto: data.mensaje });
    } catch (err) {
      setAviso({ tipo: 'error', texto: extraerMensajeError(err, 'No se pudo guardar la configuración de correo.') });
    } finally {
      setOcupado(false);
    }
  };

  const handleProbar = async () => {
    setOcupado(true);
    setAviso({ tipo: 'ok', texto: '' });
    try {
      const data = await probarSmtpEmpresa();
      setAviso({ tipo: 'ok', texto: data.mensaje });
    } catch (err) {
      setAviso({ tipo: 'error', texto: extraerMensajeError(err, 'No se pudo enviar el correo de prueba.') });
    } finally {
      setOcupado(false);
    }
  };

  return (
    <Seccion
      icono={Server}
      titulo="Correo de la empresa (SMTP)"
      subtitulo="Servidor de correo con el que se envían las alertas y los enlaces de recuperación de contraseña de tu empresa."
    >
      <form onSubmit={handleGuardar} className="flex flex-col gap-4">
        <p className="text-xs text-light">
          Si lo dejas vacío se usa el correo global de la plataforma. La contraseña se guarda cifrada y nunca se muestra.
          Para Brevo, pon «smtp-relay.brevo.com» como servidor y tu clave de API como contraseña.
        </p>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="md:col-span-2">
            <Campo etiqueta="Servidor SMTP">
              <input type="text" placeholder="smtp.gmail.com" value={host} onChange={(e) => setHost(e.target.value)} className={claseInput} />
            </Campo>
          </div>
          <Campo etiqueta="Puerto" ayuda="587 (STARTTLS) o 465 (SSL)">
            <input type="number" min={1} max={65535} value={puerto} onChange={(e) => setPuerto(e.target.value)} className={claseInput} />
          </Campo>
          <Campo etiqueta="Usuario">
            <input type="text" autoComplete="off" placeholder="alertas@tuempresa.com" value={usuario} onChange={(e) => setUsuario(e.target.value)} className={claseInput} />
          </Campo>
          <Campo etiqueta="Contraseña" ayuda={tienePassword ? 'Hay una guardada: déjalo vacío para conservarla.' : undefined}>
            <input type="password" autoComplete="new-password" placeholder={tienePassword ? '•••••••• (guardada)' : ''} value={password} onChange={(e) => setPassword(e.target.value)} className={claseInput} />
          </Campo>
          <Campo etiqueta="Remitente" ayuda="Opcional: por defecto, el usuario.">
            <input type="email" placeholder="alertas@tuempresa.com" value={remitente} onChange={(e) => setRemitente(e.target.value)} className={claseInput} />
          </Campo>
        </div>

        <Aviso tipo={aviso.tipo} texto={aviso.texto} />
        <div className="flex flex-wrap gap-3">
          <button type="submit" disabled={ocupado} className={claseBotonPrincipal}>
            <Save size={16} /> Guardar correo
          </button>
          <button type="button" onClick={handleProbar} disabled={ocupado} className={claseBotonSecundario}>
            <Send size={16} /> Enviarme un correo de prueba
          </button>
        </div>
      </form>
    </Seccion>
  );
}
