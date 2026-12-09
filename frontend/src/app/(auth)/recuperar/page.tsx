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
          <div className="bg-emerald-500/10 border border-emerald-500/20 text-emerald-500 text-sm p-3 rounded-lg">{mensaje}</div>
          <p className="text-xs text-light">
            Revisa también la carpeta de spam. El enlace caduca en 30 minutos. Si no llega, pide a un administrador
            de tu empresa que te asigne una contraseña temporal desde «Mi Equipo».
          </p>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-4">
          {error && <div className="bg-red-500/10 border border-red-500/20 text-red-500 text-xs font-medium p-3 rounded-lg text-center">{error}</div>}
          <div>
            <label className="block text-xs font-medium text-light uppercase mb-1.5">Correo electrónico</label>
            <div className="relative">
              <Mail size={18} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-light" />
              <input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} className={claseInputAuth} />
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
