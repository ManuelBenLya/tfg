"use client";

import { useState } from 'react';
import Link from 'next/link';
import { Mail } from 'lucide-react';

import TarjetaAuth, { claseBotonAuth, claseInputAuth } from '@/components/ui/TarjetaAuth';
import { extraerMensajeError } from '@/services/api';
import { solicitarRecuperacion } from '@/services/authService';

export default function RecuperarPage() {
  const [email, setEmail] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [mensaje, setMensaje] = useState('');
  const [error, setError] = useState('');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setEnviando(true);
    setError('');
    try {
      const data = await solicitarRecuperacion(email);
      setMensaje(data.mensaje);
    } catch (err) {
      setError(extraerMensajeError(err, 'No se pudo procesar la solicitud.'));
    } finally {
      setEnviando(false);
    }
  };

  return (
    <TarjetaAuth titulo="Recuperar contraseña" subtitulo="Te enviaremos un enlace para elegir una contraseña nueva.">
      {mensaje ? (
        <div className="space-y-4 text-center">
          <div className="aviso-ok text-left" role="status">{mensaje}</div>
          <p className="text-xs text-light">
            Revisa también la carpeta de spam. El enlace caduca en 30 minutos. Si no llega, pide a un administrador
            de tu empresa que te asigne una contraseña temporal desde «Mi Equipo».
          </p>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          {error && <div className="aviso-error" role="alert">{error}</div>}
          <div>
            <label htmlFor="email" className="etiqueta mb-1.5 block">Correo electrónico</label>
            <div className="relative">
              <Mail size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-light" aria-hidden="true" />
              <input id="email" type="email" required autoComplete="email" autoFocus value={email} onChange={(e) => setEmail(e.target.value)} className={claseInputAuth} />
            </div>
          </div>
          <button type="submit" disabled={enviando} className={claseBotonAuth}>
            {enviando ? 'Enviando...' : 'Enviar enlace'}
          </button>
        </form>
      )}
      <p className="text-center text-sm">
        <Link href="/login" className="text-main hover:underline">Volver al inicio de sesión</Link>
      </p>
    </TarjetaAuth>
  );
}
