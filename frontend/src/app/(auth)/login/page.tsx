"use client";

import { Suspense, useState } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { isAxiosError } from 'axios';
import { Lock, Mail, ArrowRight } from 'lucide-react';

import TarjetaAuth, { claseBotonAuth, claseInputAuth } from '@/components/ui/TarjetaAuth';
import { extraerMensajeError } from '@/services/api';
import { loginAPI, getMeAPI } from '@/services/authService';
import { guardarSesion } from '@/services/sesion';

function FormularioLogin() {
  const router = useRouter();
  const parametros = useSearchParams();
  const sesionCaducada = parametros.get('sesion') === 'caducada';
  const passwordCambiada = parametros.get('password') === 'cambiada';

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [isLoading, setIsLoading] = useState(false);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    setError('');

    try {
      const { access_token } = await loginAPI(email, password);
      const usuario = await getMeAPI(access_token);
      guardarSesion(access_token, usuario);
      router.push('/dashboard');
    } catch (err) {
      if (isAxiosError(err) && err.response?.status === 401) {
        setError('Credenciales incorrectas. Comprueba tu correo y contraseña.');
      } else {
        // 429 (demasiados intentos), servidor caído...
        setError(extraerMensajeError(err, 'Error de conexión con el servidor de autenticación.'));
      }
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <>
      {sesionCaducada && !error && (
        <div className="aviso-warn" role="status">
          Tu sesión ha caducado. Vuelve a iniciar sesión.
        </div>
      )}
      {passwordCambiada && !error && (
        <div className="aviso-ok" role="status">
          Contraseña restablecida. Ya puedes iniciar sesión con la nueva.
        </div>
      )}
      {error && (
        <div className="aviso-error" role="alert">
          {error}
        </div>
      )}

      <form onSubmit={handleLogin} className="flex flex-col gap-4">
        <div>
          <label htmlFor="email" className="etiqueta mb-1.5 block">Correo electrónico</label>
          <div className="relative">
            <Mail size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-light" aria-hidden="true" />
            <input id="email" type="email" autoComplete="username" autoFocus value={email} onChange={(e) => setEmail(e.target.value)} required className={claseInputAuth} />
          </div>
        </div>

        <div>
          <div className="flex items-center justify-between mb-1.5">
            <label htmlFor="password" className="etiqueta">Contraseña</label>
            <Link href="/recuperar" className="text-xs text-main hover:underline">¿Has olvidado tu contraseña?</Link>
          </div>
          <div className="relative">
            <Lock size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-light" aria-hidden="true" />
            <input id="password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required className={claseInputAuth} />
          </div>
        </div>

        <button type="submit" disabled={isLoading} className={claseBotonAuth}>
          {isLoading ? (
            <span>Verificando acceso...</span>
          ) : (
            <>
              <span>Iniciar Sesión</span>
              <ArrowRight size={18} />
            </>
          )}
        </button>
      </form>
    </>
  );
}

export default function LoginPage() {
  return (
    <TarjetaAuth titulo="SMI Monitoring" subtitulo="Introduce tus credenciales para acceder al panel central.">
      {/* useSearchParams necesita un límite de Suspense para el prerenderizado */}
      <Suspense fallback={null}>
        <FormularioLogin />
      </Suspense>
    </TarjetaAuth>
  );
}
