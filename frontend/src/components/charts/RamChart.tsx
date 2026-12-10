"use client";

import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';

import { COLOR, ejeTick, estiloEtiquetaTooltip, estiloTooltip, type PuntoGrafica } from './tipos';

/** Uso de RAM en % de la memoria total (el umbral de alerta también es un %). */
export default function RamChart({ data }: { data: PuntoGrafica[] }) {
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
            formatter={(valor) => [`${valor} %`, 'RAM']}
          />
          <Area type="monotone" dataKey="ram" stroke={COLOR.main} strokeWidth={2} fill={COLOR.main} fillOpacity={0.1} isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
