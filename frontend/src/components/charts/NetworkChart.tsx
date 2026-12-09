"use client";

import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';

import { estiloTooltip, type PuntoGrafica } from './tipos';

/** Latencia de red en ms. Los intervalos sin medida (ping fallido) se dibujan como huecos. */
export default function NetworkChart({ data }: { data: PuntoGrafica[] }) {
  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--border-color)" opacity={0.5} vertical={false} />
          <XAxis dataKey="time" stroke="var(--light-text-color)" fontSize={12} tickLine={false} axisLine={false} minTickGap={24} />
          <YAxis stroke="var(--light-text-color)" fontSize={12} tickLine={false} axisLine={false} />
          <Tooltip contentStyle={estiloTooltip} itemStyle={{ color: '#f59e0b' }} formatter={(valor) => [`${valor} ms`, 'Latencia']} />
          <Line type="monotone" dataKey="network" stroke="#f59e0b" strokeWidth={2} dot={false} connectNulls={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
