"use client";

import { useEffect, useState } from 'react';

/** Hora actual que se renueva cada `intervaloMs`, para textos como "hace 2 min". */
export function useAhora(intervaloMs = 15000) {
  const [ahora, setAhora] = useState(() => Date.now());
  useEffect(() => {
    const temporizador = window.setInterval(() => setAhora(Date.now()), intervaloMs);
    return () => window.clearInterval(temporizador);
  }, [intervaloMs]);
  return ahora;
}
