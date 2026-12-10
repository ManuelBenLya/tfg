import { Activity } from 'lucide-react';

import { NOMBRE_PRODUCTO } from '@/config';

/** Marco común de las pantallas públicas (login, recuperar y restablecer contraseña). */
export default function TarjetaAuth({ titulo, subtitulo, children }: { titulo: string; subtitulo: string; children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-6 bg-body p-4">
      <div className="flex items-center gap-2.5">
        <Activity size={22} className="text-main" aria-hidden="true" />
        <span className="font-mono text-xl font-bold tracking-[0.06em] text-title">{NOMBRE_PRODUCTO}</span>
      </div>

      <main className="panel flex w-full max-w-sm flex-col gap-5 p-6 shadow-2xl shadow-black/20">
        <div className="flex flex-col gap-1.5">
          <h1 className="text-xl font-semibold text-title">{titulo}</h1>
          <p className="text-sm text-light">{subtitulo}</p>
        </div>
        {children}
      </main>

      <p className="font-mono text-[11px] uppercase tracking-[0.08em] text-light">Monitorización de infraestructura · TFG 2026</p>
    </div>
  );
}

export const claseInputAuth = 'input py-2.5 pl-9';

export const claseBotonAuth = 'btn-primario mt-1 w-full py-2.5';
