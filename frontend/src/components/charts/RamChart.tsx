"use client";

import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';

import { areaBanda, lineaCritico } from './ElementosLimite';
import { COLOR, ejeTick, estiloEtiquetaTooltip, estiloTooltip, formatoValor, type PropsGrafica } from './tipos';

/** Uso de RAM en % de la memoria total (el umbral de alerta también es un %). */
export default function RamChart({ data, critico }: PropsGrafica) {
  return (
    <div className="h-52 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke={COLOR.borde} />
          <XAxis dataKey="time" tick={ejeTick} tickLine={false} axisLine={false} minTickGap={28} />
          <YAxis domain={[0, 100]} ticks={[0, 50, 100]} tick={ejeTick} tickLine={false} axisLine={false} tickFormatter={(valor) => `${valor}%`} />
          <Tooltip
            contentStyle={estiloTooltip}
            labelStyle={estiloEtiquetaTooltip}
            itemStyle={{ color: COLOR.main }}
            cursor={{ stroke: COLOR.tenue, strokeDasharray: '3 3' }}
            formatter={(valor, nombre) => [formatoValor(valor, '%'), nombre]}
          />
          {areaBanda('bandaRam')}
          {lineaCritico(critico)}
          <Area type="monotone" dataKey="ram" name="RAM" stroke={COLOR.main} strokeWidth={2} fill={COLOR.main} fillOpacity={0.1} isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
