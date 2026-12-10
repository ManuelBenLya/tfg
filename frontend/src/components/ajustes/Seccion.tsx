import type { LucideIcon } from 'lucide-react';

export function Seccion({ icono: Icono, titulo, subtitulo, children }: {
  icono: LucideIcon;
  titulo: string;
  subtitulo: string;
  children: React.ReactNode;
}) {
  return (
    <section className="panel grid grid-cols-1 gap-5 p-5 md:grid-cols-[220px_1fr] md:gap-8">
      <div className="flex flex-col gap-1.5">
        <h2 className="titulo-panel flex items-center gap-2">
          <Icono size={15} className="text-main" aria-hidden="true" />
          {titulo}
        </h2>
        <p className="text-xs leading-relaxed text-light">{subtitulo}</p>
      </div>
      <div className="flex min-w-0 flex-col gap-4">{children}</div>
    </section>
  );
}

export function Aviso({ tipo, texto }: { tipo: 'ok' | 'error'; texto: string }) {
  if (!texto) return null;
  return (
    <div className={tipo === 'ok' ? 'aviso-ok' : 'aviso-error'} role={tipo === 'ok' ? 'status' : 'alert'}>
      {texto}
    </div>
  );
}

export function Campo({ etiqueta, ayuda, children }: { etiqueta: string; ayuda?: string; children: React.ReactNode }) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="etiqueta">{etiqueta}</span>
      {children}
      {ayuda && <span className="text-xs text-light">{ayuda}</span>}
    </label>
  );
}

export const claseInput = 'input';
export const claseBotonPrincipal = 'btn-primario self-start';
export const claseBotonSecundario = 'btn-secundario self-start';
