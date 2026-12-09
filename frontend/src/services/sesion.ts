"use client";

import { useMemo, useSyncExternalStore } from 'react';
import type { Usuario, UsuarioResumen } from './tipos';

/**
 * Sesión del usuario en el navegador (token JWT + datos básicos del usuario).
 * Los componentes la leen con useSyncExternalStore: así se enteran de los cambios
 * (login, logout, sesión caducada en otra pestaña) sin efectos ni estados duplicados.
 */

const CLAVE_TOKEN = 'token';
const CLAVE_USUARIO = 'usuario';
const EVENTO_SESION = 'smi-sesion';

export interface UsuarioSesion extends UsuarioResumen {
  empresa_id: string;
}

const avisarCambio = () => window.dispatchEvent(new Event(EVENTO_SESION));

export function guardarSesion(token: string, usuario: Usuario) {
  // Solo los datos necesarios para la interfaz (no los webhooks, que son secretos)
  const datos: UsuarioSesion = { id: usuario.id, email: usuario.email, rol: usuario.rol, empresa_id: usuario.empresa_id };
  localStorage.setItem(CLAVE_TOKEN, token);
  localStorage.setItem(CLAVE_USUARIO, JSON.stringify(datos));
  avisarCambio();
}

export function actualizarToken(token: string) {
  localStorage.setItem(CLAVE_TOKEN, token);
  avisarCambio();
}

export function cerrarSesion() {
  localStorage.removeItem(CLAVE_TOKEN);
  localStorage.removeItem(CLAVE_USUARIO);
  avisarCambio();
}

export function obtenerToken(): string | null {
  return typeof window === 'undefined' ? null : localStorage.getItem(CLAVE_TOKEN);
}

function suscribir(aviso: () => void) {
  window.addEventListener('storage', aviso);
  window.addEventListener(EVENTO_SESION, aviso);
  return () => {
    window.removeEventListener('storage', aviso);
    window.removeEventListener(EVENTO_SESION, aviso);
  };
}

const sinSuscripcion = () => () => {};

/** true en el navegador una vez hidratado; false durante el renderizado en el servidor. */
export function useEsCliente(): boolean {
  return useSyncExternalStore(sinSuscripcion, () => true, () => false);
}

/** null mientras no se sabe (renderizado en servidor); después, si hay token guardado. */
export function useHaySesion(): boolean | null {
  return useSyncExternalStore(suscribir, () => localStorage.getItem(CLAVE_TOKEN) !== null, () => null);
}

export function useUsuarioActual(): UsuarioSesion | null {
  const guardado = useSyncExternalStore(suscribir, () => localStorage.getItem(CLAVE_USUARIO), () => null);
  return useMemo(() => {
    if (!guardado) return null;
    try {
      return JSON.parse(guardado) as UsuarioSesion;
    } catch {
      return null;
    }
  }, [guardado]);
}
