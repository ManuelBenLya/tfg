import { formatoNumero } from '@/services/formato';

export interface SectorDisco {
  name: string;
  value: number;
}

// Tonos del color de acento para lo ocupado y el color de borde para lo libre
const TONOS = [
  'rgb(var(--c-main))',
  'rgb(var(--c-main) / 0.65)',
  'rgb(var(--c-main) / 0.4)',
  'rgb(var(--c-light) / 0.75)',
  'rgb(var(--c-border))',
];

/** Barra apilada con el reparto del disco y una leyenda con los GB de cada parte. */
export default function DiskChart({ data }: { data: SectorDisco[] }) {
  const total = data.reduce((suma, sector) => suma + sector.value, 0);

  return (
    <div className="flex flex-col gap-4">
      <div className="flex h-3 w-full overflow-hidden rounded-sm bg-raised" role="img" aria-label="Reparto del espacio en disco">
        {total > 0 && data.map((sector, i) => (
          sector.value > 0 && (
            <div key={sector.name} style={{ width: `${(sector.value / total) * 100}%`, backgroundColor: TONOS[i % TONOS.length] }} />
          )
        ))}
      </div>
      <ul className="flex flex-col gap-2">
        {data.map((sector, i) => (
          <li key={sector.name} className="flex items-center justify-between gap-3 text-[13px]">
            <span className="flex items-center gap-2 text-text">
              <span className="h-2.5 w-2.5 rounded-sm" style={{ backgroundColor: TONOS[i % TONOS.length] }} aria-hidden="true" />
              {sector.name}
            </span>
            <span className="font-mono text-light">{formatoNumero(sector.value, 1)} GB</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
