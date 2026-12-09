"use client";

import { useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { Loader2 } from 'lucide-react';

import { useHaySesion } from '@/services/sesion';

/**
 * Protege las páginas del panel: sin sesión iniciada redirige al login.
 * Antes se podía abrir /dashboard sin haber iniciado sesión (solo fallaban las peticiones).
 */
export default function AuthGuard({ children }: { children: React.ReactNode }) {
  const haySesion = useHaySesion();
  const router = useRouter();

  useEffect(() => {
    if (haySesion === false) router.replace('/login');
  }, [haySesion, router]);

  if (!haySesion) {
    return (
      <div className="flex h-screen items-center justify-center bg-body">
        <Loader2 className="animate-spin text-main" size={28} />
      </div>
    );
  }

  return <>{children}</>;
}
