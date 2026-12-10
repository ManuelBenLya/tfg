"use client";

import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';

import { COLOR, ejeTick, estiloEtiquetaTooltip, estiloTooltip, type PuntoGrafica } from './tipos';

/** Latencia de red en ms. Los intervalos sin medida (ping fallido) se dibujan como huecos. */
export default function NetworkChart({ data }: { data: PuntoGrafica[] }) {
  return (
    <div className="h-52 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke={COLOR.borde} />
          <XAxis dataKey="time" tick={ejeTick} tickLine={false} axisLine={false} minTickGap={28} />
          <YAxis tick={ejeTick} tickLine={false} axisLine={false} width={64} allowDecimals={false} />
          <Tooltip
            contentStyle={estiloTooltip}
            labelStyle={estiloEtiquetaTooltip}
            itemStyle={{ color: COLOR.main }}
            cursor={{ stroke: COLOR.tenue, strokeDasharray: '3 3' }}
            formatter={(valor) => [`${valor} ms`, 'Latencia']}
          />
          <Line type="monotone" dataKey="network" stroke={COLOR.main} strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
