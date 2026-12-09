import { Shield } from 'lucide-react';

/** Marco común de las pantallas públicas (login, recuperar y restablecer contraseña). */
export default function TarjetaAuth({ titulo, subtitulo, children }: { titulo: string; subtitulo: string; children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-body flex items-center justify-center p-4">
      <div className="max-w-md w-full bg-surface border border-border rounded-2xl shadow-lg p-8 space-y-6">
        <div className="text-center space-y-2">
          <div className="inline-flex p-3 bg-main/10 text-main rounded-2xl border border-main/20 mb-1">
            <Shield size={32} />
          </div>
          <h1 className="text-2xl font-bold text-title">{titulo}</h1>
          <p className="text-text text-sm">{subtitulo}</p>
        </div>

        {children}

        <div className="text-center pt-2 border-t border-border">
          <p className="text-xs text-light">SMI · Sistema de Monitorización de Infraestructura · TFG 2026</p>
        </div>
      </div>
    </div>
  );
}

export const claseInputAuth =
  'w-full bg-body border border-border rounded-lg pl-10 pr-4 py-2.5 text-title text-sm focus:outline-none focus:border-main transition-colors';

export const claseBotonAuth =
  'w-full mt-2 flex items-center justify-center gap-2 bg-main hover:bg-opacity-90 text-white py-2.5 rounded-lg font-medium transition-all shadow-sm disabled:opacity-50 cursor-pointer';
