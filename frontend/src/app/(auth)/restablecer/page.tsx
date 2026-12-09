"use client";

import { Suspense, useState } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { Lock } from 'lucide-react';

import TarjetaAuth, { claseBotonAuth, claseInputAuth } from '@/components/ui/TarjetaAuth';
import { extraerMensajeError } from '@/services/api';
import { restablecerPassword } from '@/services/authService';

function FormularioRestablecer() {
  const router = useRouter();
  const token = useSearchParams().get('token') ?? '';

  const [nueva, setNueva] = useState('');
  const [repetida, setRepetida] = useState('');
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState('');

  if (!token) {
    return (
      <div className="bg-red-500/10 border border-red-500/20 text-red-500 text-sm p-3 rounded-lg text-center">
        El enlace no es válido. <Link href="/recuperar" className="underline">Solicita uno nuevo</Link>.
      </div>
    );
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (nueva !== repetida) {
      setError('Las dos contraseñas no coinciden.');
      return;
    }
    setGuardando(true);
    setError('');
    try {
      await restablecerPassword(token, nueva);
      router.replace('/login?password=cambiada');
    } catch (err) {
      setError(extraerMensajeError(err, 'No se pudo restablecer la contraseña.'));
    } finally {
      setGuardando(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      {error && <div className="bg-red-500/10 border border-red-500/20 text-red-500 text-xs font-medium p-3 rounded-lg text-center">{error}</div>}
      <div>
        <label className="block text-xs font-medium text-light uppercase mb-1.5">Nueva contraseña</label>
        <div className="relative">
          <Lock size={18} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-light" />
          <input type="password" required minLength={8} autoComplete="new-password" placeholder="Mínimo 8 caracteres" value={nueva} onChange={(e) => setNueva(e.target.value)} className={claseInputAuth} />
        </div>
      </div>
      <div>
        <label className="block text-xs font-medium text-light uppercase mb-1.5">Repite la contraseña</label>
        <div className="relative">
          <Lock size={18} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-light" />
          <input type="password" required minLength={8} autoComplete="new-password" value={repetida} onChange={(e) => setRepetida(e.target.value)} className={claseInputAuth} />
        </div>
      </div>
      <button type="submit" disabled={guardando} className={claseBotonAuth}>
        {guardando ? 'Guardando...' : 'Guardar contraseña'}
      </button>
    </form>
  );
}

export default function RestablecerPage() {
  return (
    <TarjetaAuth titulo="Nueva contraseña" subtitulo="Elige una contraseña nueva para tu cuenta.">
      <Suspense fallback={null}>
        <FormularioRestablecer />
      </Suspense>
    </TarjetaAuth>
  );
}
