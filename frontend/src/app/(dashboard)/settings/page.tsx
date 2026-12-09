"use client";

import { Key, User } from 'lucide-react';

import SeccionAgente from '@/components/ajustes/SeccionAgente';
import SeccionNotificaciones from '@/components/ajustes/SeccionNotificaciones';
import SeccionPassword from '@/components/ajustes/SeccionPassword';
import SeccionSmtp from '@/components/ajustes/SeccionSmtp';
import { Aviso, Seccion } from '@/components/ajustes/Seccion';
import { useCarga } from '@/hooks/useCarga';
import { extraerMensajeError } from '@/services/api';
import { getMeAPI, getSmtpEmpresa } from '@/services/authService';
import { useUsuarioActual } from '@/services/sesion';

function SmtpEmpresa() {
  const smtp = useCarga(getSmtpEmpresa, 'smtp');
  if (smtp.error) return <Aviso tipo="error" texto={extraerMensajeError(smtp.error, 'No se pudo cargar la configuración de correo.')} />;
  if (!smtp.datos) return null;
  return <SeccionSmtp inicial={smtp.datos} />;
}

export default function SettingsPage() {
  const sesion = useUsuarioActual();
  const perfil = useCarga(() => getMeAPI(), 'perfil');

  if (perfil.cargando) {
    return <div className="p-8 text-light text-sm animate-pulse">Cargando configuración...</div>;
  }
  if (!perfil.datos) {
    return <Aviso tipo="error" texto={extraerMensajeError(perfil.error, 'No se pudo cargar tu perfil.')} />;
  }

  const usuario = perfil.datos;

  return (
    <div className="space-y-6 max-w-4xl pb-10">
      <header>
        <h1 className="text-3xl font-bold text-title">Ajustes de la Plataforma</h1>
        <p className="text-text mt-1">Tu cuenta, los canales de alerta y la instalación del agente.</p>
      </header>

      <Seccion icono={User} titulo="Perfil de Cuenta" subtitulo="Información personal y nivel de acceso.">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          <div>
            <label className="block text-xs font-medium text-light uppercase mb-1.5">Correo electrónico</label>
            <input
              type="email" disabled value={usuario.email}
              className="w-full bg-body/50 border border-border rounded-lg px-3.5 py-2 text-light text-sm font-mono cursor-not-allowed"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-light uppercase mb-1.5">Rol en el sistema</label>
            <div className="w-full bg-body border border-border rounded-lg px-3.5 py-2 text-title text-sm flex items-center gap-2">
              <Key size={14} className="text-amber-500" />
              <span className="font-medium text-amber-500">{usuario.rol === 'admin' ? 'Administrador' : 'Técnico'}</span>
            </div>
          </div>
        </div>
      </Seccion>

      <SeccionPassword />
      <SeccionNotificaciones usuario={usuario} />
      {sesion?.rol === 'admin' && <SmtpEmpresa />}
      <SeccionAgente />
    </div>
  );
}
