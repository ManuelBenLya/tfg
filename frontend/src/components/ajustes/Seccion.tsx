import type { LucideIcon } from 'lucide-react';

export function Seccion({ icono: Icono, titulo, subtitulo, children }: {
  icono: LucideIcon;
  titulo: string;
  subtitulo: string;
  children: React.ReactNode;
}) {
  return (
    <section className="bg-surface p-6 rounded-xl border border-border shadow-sm space-y-5">
      <div className="flex items-center gap-3 pb-3 border-b border-border">
        <span className="p-2 bg-body rounded-lg text-main"><Icono size={20} /></span>
        <div>
          <h2 className="text-lg font-semibold text-title">{titulo}</h2>
          <p className="text-xs text-light">{subtitulo}</p>
        </div>
      </div>
      {children}
    </section>
  );
}

export function Aviso({ tipo, texto }: { tipo: 'ok' | 'error'; texto: string }) {
  if (!texto) return null;
  const clases = tipo === 'ok'
    ? 'bg-emerald-500/10 border-emerald-500/20 text-emerald-500'
    : 'bg-red-500/10 border-red-500/20 text-red-500';
  return <div className={`border px-4 py-3 rounded-lg text-sm ${clases}`}>{texto}</div>;
}

export function Campo({ etiqueta, ayuda, children }: { etiqueta: string; ayuda?: string; children: React.ReactNode }) {
  return (
    <div>
      <label className="block text-xs font-medium text-light uppercase mb-1.5">{etiqueta}</label>
      {children}
      {ayuda && <p className="text-[11px] text-light mt-1">{ayuda}</p>}
    </div>
  );
}

export const claseInput =
  'w-full bg-body border border-border rounded-lg px-3.5 py-2.5 text-title text-sm focus:outline-none focus:border-main placeholder:text-gray-500';

export const claseBotonPrincipal =
  'inline-flex items-center justify-center gap-2 bg-main hover:bg-opacity-90 text-white px-5 py-2.5 rounded-lg text-sm font-medium transition-all shadow-sm disabled:opacity-50';

export const claseBotonSecundario =
  'inline-flex items-center justify-center gap-2 bg-body hover:bg-border text-title border border-border px-5 py-2.5 rounded-lg text-sm font-medium transition-colors disabled:opacity-50';
