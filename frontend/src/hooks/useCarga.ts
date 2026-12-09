"use client";

import { useCallback, useEffect, useRef, useState } from 'react';

interface EstadoCarga<T> {
  datos: T | undefined;
  error: unknown;
  cargando: boolean;
}

/**
 * Carga datos de la API al montar el componente, cada vez que cambia `clave` y,
 * opcionalmente, de forma periódica cada `intervaloMs`. `recargar()` fuerza una carga.
 * Centraliza el patrón que antes repetía cada página (useEffect + setInterval + estados).
 */
export function useCarga<T>(cargar: () => Promise<T>, clave: string, intervaloMs?: number) {
  const [estado, setEstado] = useState<EstadoCarga<T>>({ datos: undefined, error: null, cargando: true });
  const [version, setVersion] = useState(0);

  // Siempre la versión más reciente de `cargar`, sin tener que reiniciar el efecto
  const cargarRef = useRef(cargar);
  useEffect(() => {
    cargarRef.current = cargar;
  });

  useEffect(() => {
    let activo = true;

    const ejecutar = async () => {
      try {
        const datos = await cargarRef.current();
        if (activo) setEstado({ datos, error: null, cargando: false });
      } catch (error) {
        if (activo) setEstado((previo) => ({ ...previo, error, cargando: false }));
      }
    };

    void ejecutar();
    const temporizador = intervaloMs ? window.setInterval(ejecutar, intervaloMs) : undefined;

    return () => {
      activo = false;
      if (temporizador !== undefined) window.clearInterval(temporizador);
    };
  }, [clave, version, intervaloMs]);

  const recargar = useCallback(() => setVersion((v) => v + 1), []);

  return { ...estado, recargar };
}
