"use client";

import { AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';

import { estiloTooltip, type PuntoGrafica } from './tipos';

export default function CpuChart({ data }: { data: PuntoGrafica[] }) {
  const mainColor = "#1083D6";

  return (
    <div className="h-72 w-full mt-6">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
          <defs>
            <linearGradient id="colorCpu" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor={mainColor} stopOpacity={0.3} />
              <stop offset="95%" stopColor={mainColor} stopOpacity={0} />
            </linearGradient>
          </defs>

          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border-color)" opacity={0.5} />
          <XAxis dataKey="time" stroke="var(--light-text-color)" fontSize={12} tickLine={false} axisLine={false} minTickGap={24} />
          <YAxis domain={[0, 100]} stroke="var(--light-text-color)" fontSize={12} tickLine={false} axisLine={false} tickFormatter={(value) => `${value}%`} />

          <Tooltip contentStyle={estiloTooltip} itemStyle={{ color: mainColor, fontWeight: 'bold' }} formatter={(valor) => [`${valor} %`, 'Uso de CPU']} />

          <Area type="monotone" dataKey="cpu" name="Uso de CPU" stroke={mainColor} strokeWidth={3} fillOpacity={1} fill="url(#colorCpu)" />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
