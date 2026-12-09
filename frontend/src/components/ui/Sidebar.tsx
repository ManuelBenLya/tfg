"use client";

import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { LayoutDashboard, Server, Bell, Settings, LogOut, Users, Activity } from 'lucide-react';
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
  { href: '/dashboard', texto: 'Panel Principal', icono: LayoutDashboard },
  { href: '/servers', texto: 'Servidores', icono: Server },
  { href: '/alerts', texto: 'Alertas', icono: Bell },
  // La sección "Mi Equipo" solo es visible para administradores
  { href: '/equipo', texto: 'Mi Equipo', icono: Users, soloAdmin: true },
  { href: '/settings', texto: 'Ajustes', icono: Settings },
];

export default function Sidebar() {
  const router = useRouter();
  const ruta = usePathname();
  const usuario = useUsuarioActual();

  const handleLogout = () => {
    cerrarSesion();
    router.push('/login');
  };

  return (
    <aside className="w-64 bg-surface h-screen flex flex-col shrink-0 border-r border-border transition-colors duration-300">
      <div className="h-16 flex items-center justify-center gap-2 border-b border-border">
        <Activity size={20} className="text-main" />
        <h1 className="text-xl font-bold tracking-wider text-main">{NOMBRE_PRODUCTO}</h1>
      </div>

      <nav className="flex-1 py-6 px-4 space-y-2">
        {ENLACES.filter((e) => !e.soloAdmin || usuario?.rol === 'admin').map(({ href, texto, icono: Icono }) => {
          const activo = ruta === href;
          return (
            <Link
              key={href}
              href={href}
              className={`flex items-center gap-3 px-4 py-3 rounded-lg transition-colors group ${
                activo ? 'bg-body text-title font-semibold' : 'text-text hover:bg-body hover:text-title'
              }`}
            >
              <Icono size={20} className={activo ? 'text-main' : 'text-light group-hover:text-main'} />
              <span className="font-medium">{texto}</span>
            </Link>
          );
        })}
      </nav>

      <div className="px-4 pb-2 text-xs text-light truncate" title={usuario?.email}>
        {usuario?.email}
      </div>
      <div className="p-4 border-t border-border flex items-center justify-between">
        <ThemeToggle />
        <button
          onClick={handleLogout}
          className="flex items-center gap-2 px-3 py-2 text-red-500 hover:bg-body rounded-lg transition-colors"
        >
          <LogOut size={20} />
          <span className="font-medium text-sm">Salir</span>
        </button>
      </div>
    </aside>
  );
}
