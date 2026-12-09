"use client";

import { AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';

import { estiloTooltip, type PuntoGrafica } from './tipos';

/** Uso de RAM en % de la memoria total (el umbral de alerta también es un %). */
export default function RamChart({ data }: { data: PuntoGrafica[] }) {
  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--border-color)" opacity={0.5} vertical={false} />
          <XAxis dataKey="time" stroke="var(--light-text-color)" fontSize={12} tickLine={false} axisLine={false} minTickGap={24} />
          <YAxis domain={[0, 100]} stroke="var(--light-text-color)" fontSize={12} tickLine={false} axisLine={false} tickFormatter={(value) => `${value}%`} />
          <Tooltip contentStyle={estiloTooltip} itemStyle={{ color: '#10b981' }} formatter={(valor) => [`${valor} %`, 'RAM en uso']} />
          <Area type="monotone" dataKey="ram" stroke="#10b981" fill="#10b981" fillOpacity={0.2} strokeWidth={2} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
