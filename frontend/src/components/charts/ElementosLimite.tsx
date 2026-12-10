"use client";

import { Area, ReferenceLine } from 'recharts';

import { COLOR, NOMBRE_BANDA } from './tipos';

/*
 * Piezas comunes de las gráficas de CPU, RAM y latencia con un servidor elegido. Se devuelven
 * como funciones (no como componentes) porque recharts solo reconoce sus propios elementos
 * como hijos directos de la gráfica.
 */

/** Banda de lo normal para la hora (umbrales dinámicos): va debajo de la línea medida. */
export function areaBanda(clave: 'bandaCpu' | 'bandaRam' | 'bandaRed') {
  return (
    <Area
      key="banda"
      type="monotone"
      dataKey={clave}
      name={NOMBRE_BANDA}
      stroke={COLOR.ok}
      strokeOpacity={0.35}
      strokeDasharray="2 3"
      fill={COLOR.ok}
      fillOpacity={0.1}
      activeDot={false}
      connectNulls={false}
      isAnimationActive={false}
    />
  );
}

/** Límite crítico del servidor. Si queda fuera de la escala de la gráfica, no se dibuja. */
export function lineaCritico(critico: number | null | undefined) {
  if (critico === null || critico === undefined) return null;
  return (
    <ReferenceLine
      key="critico"
      y={critico}
      stroke={COLOR.peligro}
      strokeOpacity={0.7}
      strokeDasharray="4 4"
      label={{ value: 'crítico', position: 'insideTopRight', fill: COLOR.peligro, fontSize: 10, fontFamily: 'var(--font-mono)' }}
    />
  );
}
