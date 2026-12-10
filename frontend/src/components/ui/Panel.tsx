/** Contenedor con borde fino y título en monoespaciada: la pieza básica de todas las pantallas. */
export default function Panel({
  titulo,
  extra,
  children,
  className = '',
}: {
  titulo?: React.ReactNode;
  extra?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={`panel flex min-w-0 flex-col gap-3 p-4 ${className}`}>
      {(titulo || extra) && (
        <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
          {titulo && <h2 className="titulo-panel">{titulo}</h2>}
          {extra}
        </div>
      )}
      {children}
    </section>
  );
}

/** Mensaje centrado para paneles sin datos. */
export function SinDatos({ children, alto = 'h-48' }: { children: React.ReactNode; alto?: string }) {
  return <div className={`flex ${alto} items-center justify-center px-4 text-center text-sm text-light`}>{children}</div>;
}

/** Cabecera de página: ruta en monoespaciada, título y controles a la derecha. */
export function CabeceraPagina({
  ruta,
  titulo,
  descripcion,
  children,
}: {
  ruta: string;
  titulo: string;
  descripcion?: string;
  children?: React.ReactNode;
}) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div className="flex flex-col gap-1.5">
        <span className="etiqueta tracking-[0.1em]">{ruta}</span>
        <h1 className="text-2xl font-semibold text-title">{titulo}</h1>
        {descripcion && <p className="text-sm text-light">{descripcion}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-2.5">{children}</div>}
    </header>
  );
}
