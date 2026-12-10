"use client";

import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';

import { areaBanda, lineaCritico } from './ElementosLimite';
import { COLOR, ejeTick, estiloEtiquetaTooltip, estiloTooltip, formatoValor, type PropsGrafica } from './tipos';

export default function CpuChart({ data, critico }: PropsGrafica) {
  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke={COLOR.borde} />
          <XAxis dataKey="time" tick={ejeTick} tickLine={false} axisLine={false} minTickGap={28} />
          <YAxis domain={[0, 100]} ticks={[0, 25, 50, 75, 100]} tick={ejeTick} tickLine={false} axisLine={false} tickFormatter={(valor) => `${valor}%`} />
          <Tooltip
            contentStyle={estiloTooltip}
            labelStyle={estiloEtiquetaTooltip}
            itemStyle={{ color: COLOR.main }}
            cursor={{ stroke: COLOR.tenue, strokeDasharray: '3 3' }}
            formatter={(valor, nombre) => [formatoValor(valor, '%'), nombre]}
          />
          {areaBanda('bandaCpu')}
          {lineaCritico(critico)}
          <Area type="monotone" dataKey="cpu" name="CPU" stroke={COLOR.main} strokeWidth={2} fill={COLOR.main} fillOpacity={0.1} isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
