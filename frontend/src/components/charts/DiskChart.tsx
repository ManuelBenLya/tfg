"use client";

import { PieChart, Pie, Cell, Tooltip, ResponsiveContainer, Legend } from 'recharts';

import { estiloTooltip } from './tipos';

export interface SectorDisco {
  name: string;
  value: number;
}

// Colores: Azul (SO), Verde (BD), Naranja (Logs), Violeta (Otros), Gris (Libre)
const COLORES = ['#3b82f6', '#10b981', '#f59e0b', '#8b5cf6', '#71717a'];

export default function DiskChart({ data }: { data: SectorDisco[] }) {
  return (
    <div className="h-64 w-full mt-4">
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie data={data} cx="50%" cy="50%" innerRadius={60} outerRadius={90} paddingAngle={5} dataKey="value" stroke="none">
            {data.map((sector, indice) => (
              <Cell key={sector.name} fill={COLORES[indice % COLORES.length]} />
            ))}
          </Pie>
          <Tooltip formatter={(valor) => [`${valor} GB`, 'Espacio']} contentStyle={estiloTooltip} itemStyle={{ color: 'var(--text-color)' }} />
          <Legend verticalAlign="bottom" height={36} iconType="circle" />
        </PieChart>
      </ResponsiveContainer>
    </div>
  );
}
