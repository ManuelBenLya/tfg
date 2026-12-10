import { Check } from 'lucide-react';

/** Casilla de verificación con el estilo del panel; el input real queda accesible por teclado. */
export default function Casilla({ marcada, deshabilitada = false, onChange, children, className = '' }: {
  marcada: boolean;
  deshabilitada?: boolean;
  onChange: () => void;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <label className={`group flex items-center gap-3 ${deshabilitada ? 'cursor-not-allowed' : 'cursor-pointer'} ${className}`}>
      <input type="checkbox" className="peer sr-only" checked={marcada} disabled={deshabilitada} onChange={onChange} />
      <span
        aria-hidden="true"
        className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-sm border transition-colors peer-focus-visible:ring-2 peer-focus-visible:ring-main/50 ${
          marcada ? 'border-main bg-main text-on-main' : 'border-light/60 text-transparent group-hover:border-text'
        } ${deshabilitada ? 'opacity-40' : ''}`}
      >
        <Check size={12} strokeWidth={3} />
      </span>
      {children}
    </label>
  );
}
