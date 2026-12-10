"use client";

import { CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';

import { areaBanda, lineaCritico } from './ElementosLimite';
import { COLOR, ejeTick, estiloEtiquetaTooltip, estiloTooltip, formatoValor, type PropsGrafica } from './tipos';

/** Latencia de red en ms. Los intervalos sin medida (ping fallido) se dibujan como huecos. */
export default function NetworkChart({ data, critico }: PropsGrafica) {
  return (
    <div className="h-52 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke={COLOR.borde} />
          <XAxis dataKey="time" tick={ejeTick} tickLine={false} axisLine={false} minTickGap={28} />
          <YAxis tick={ejeTick} tickLine={false} axisLine={false} width={64} allowDecimals={false} />
          <Tooltip
            contentStyle={estiloTooltip}
            labelStyle={estiloEtiquetaTooltip}
            itemStyle={{ color: COLOR.main }}
            cursor={{ stroke: COLOR.tenue, strokeDasharray: '3 3' }}
            formatter={(valor, nombre) => [formatoValor(valor, 'ms'), nombre]}
          />
          {areaBanda('bandaRed')}
          {lineaCritico(critico)}
          <Line type="monotone" dataKey="network" name="Latencia" stroke={COLOR.main} strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
