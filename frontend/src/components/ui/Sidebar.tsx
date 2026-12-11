"use client";

import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { Activity, Bell, Boxes, LayoutDashboard, LogOut, ScrollText, Server, SlidersHorizontal, Users } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';

import ThemeToggle from './ThemeToggle';
import { NOMBRE_PRODUCTO } from '@/config';
import { cerrarSesion, useUsuarioActual } from '@/services/sesion';

interface Enlace {
  href: string;
  texto: string;
  icono: LucideIcon;
  soloAdmin?: boolean;
}

const ENLACES: Enlace[] = [
  { href: '/dashboard', texto: 'Panel principal', icono: LayoutDashboard },
  { href: '/servers', texto: 'Servidores', icono: Server },
  { href: '/servicios', texto: 'Servicios', icono: Boxes },
  { href: '/alerts', texto: 'Alertas', icono: Bell },
  // "Mi equipo" y "Auditoría" solo son visibles para administradores
  { href: '/equipo', texto: 'Mi equipo', icono: Users, soloAdmin: true },
  { href: '/auditoria', texto: 'Auditoría', icono: ScrollText, soloAdmin: true },
  { href: '/settings', texto: 'Ajustes', icono: SlidersHorizontal },
];

export default function Sidebar({ alertasActivas = 0, alertasCriticas = 0 }: { alertasActivas?: number; alertasCriticas?: number }) {
  const router = useRouter();
  const ruta = usePathname();
  const usuario = useUsuarioActual();

  const handleLogout = () => {
    cerrarSesion();
    router.push('/login');
  };

  return (
    <aside className="flex w-full shrink-0 flex-col gap-6 border-b border-border bg-sidebar px-3.5 py-5 md:h-screen md:w-60 md:gap-7 md:border-b-0 md:border-r">
      <div className="flex items-center gap-2.5 px-2">
        <Activity size={20} className="text-main" aria-hidden="true" />
        <span className="font-mono text-lg font-bold tracking-[0.06em] text-title">{NOMBRE_PRODUCTO}</span>
        <span className="rounded-sm border border-border px-1.5 py-0.5 font-mono text-[10px] text-light">v1.3</span>
      </div>

      <nav className="flex flex-row flex-wrap gap-0.5 md:flex-col" aria-label="Secciones">
        {ENLACES.filter((e) => !e.soloAdmin || usuario?.rol === 'admin').map(({ href, texto, icono: Icono }) => {
          const activo = ruta === href;
          return (
            <Link
              key={href}
              href={href}
              aria-current={activo ? 'page' : undefined}
              className={`group flex items-center gap-2.5 rounded px-2.5 py-2 text-sm transition-colors ${
                activo ? 'bg-raised font-medium text-title' : 'text-light hover:bg-raised/60 hover:text-title'
              }`}
            >
              <Icono size={16} className={activo ? 'text-main' : 'text-light group-hover:text-title'} aria-hidden="true" />
              {texto}
              {href === '/alerts' && alertasActivas > 0 && (
                <span
                  className={`ml-auto rounded-sm px-1.5 font-mono text-[11px] font-bold text-body ${alertasCriticas > 0 ? 'bg-danger' : 'bg-warn'}`}
                  aria-label={alertasCriticas > 0 ? `${alertasActivas} activas, ${alertasCriticas} críticas` : `${alertasActivas} activas`}
                >
                  {alertasActivas}
                </span>
              )}
            </Link>
          );
        })}
      </nav>

      <div className="mt-auto flex flex-col gap-3 px-2">
        <span className="truncate font-mono text-xs text-light" title={usuario?.email}>{usuario?.email}</span>
        <div className="flex items-center justify-between gap-2">
          <button onClick={handleLogout} className="btn-secundario px-3 py-1.5 text-[13px]">
            <LogOut size={14} aria-hidden="true" /> Cerrar sesión
          </button>
          <ThemeToggle />
        </div>
      </div>
    </aside>
  );
}
