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
        <div className="bg-amber-500/10 border border-amber-500/20 text-amber-600 dark:text-amber-400 text-xs font-medium p-3 rounded-lg text-center">
          Tu sesión ha caducado. Vuelve a iniciar sesión.
        </div>
      )}
      {passwordCambiada && !error && (
        <div className="bg-emerald-500/10 border border-emerald-500/20 text-emerald-500 text-xs font-medium p-3 rounded-lg text-center">
          Contraseña restablecida. Ya puedes iniciar sesión con la nueva.
        </div>
      )}
      {error && (
        <div className="bg-red-500/10 border border-red-500/20 text-red-500 text-xs font-medium p-3 rounded-lg text-center">
          {error}
        </div>
      )}

      <form onSubmit={handleLogin} className="space-y-4">
        <div>
          <label className="block text-xs font-medium text-light uppercase mb-1.5">Correo electrónico</label>
          <div className="relative">
            <Mail size={18} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-light" />
            <input type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required className={claseInputAuth} />
          </div>
        </div>

        <div>
          <div className="flex items-center justify-between mb-1.5">
            <label className="block text-xs font-medium text-light uppercase">Contraseña</label>
            <Link href="/recuperar" className="text-xs text-main hover:underline">¿Has olvidado tu contraseña?</Link>
          </div>
          <div className="relative">
            <Lock size={18} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-light" />
            <input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required className={claseInputAuth} />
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
