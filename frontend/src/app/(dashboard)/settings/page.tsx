"use client";

import { User } from 'lucide-react';

import SeccionAgente from '@/components/ajustes/SeccionAgente';
import SeccionNotificaciones from '@/components/ajustes/SeccionNotificaciones';
import SeccionPassword from '@/components/ajustes/SeccionPassword';
import SeccionSmtp from '@/components/ajustes/SeccionSmtp';
import { Aviso, Campo, Seccion } from '@/components/ajustes/Seccion';
import { CabeceraPagina } from '@/components/ui/Panel';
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
    return <div className="animate-pulse p-8 text-sm text-light">Cargando ajustes...</div>;
  }
  if (!perfil.datos) {
    return <Aviso tipo="error" texto={extraerMensajeError(perfil.error, 'No se pudo cargar tu perfil.')} />;
  }

  const usuario = perfil.datos;

  return (
    <div className="mx-auto flex max-w-5xl flex-col gap-4 pb-10">
      <div className="mb-1">
        <CabeceraPagina ruta="Cuenta / Ajustes" titulo="Ajustes" descripcion="Tu cuenta, los canales de aviso y la instalación del agente." />
      </div>

      <Seccion icono={User} titulo="Cuenta" subtitulo="Tu correo y tu nivel de acceso.">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Campo etiqueta="Correo electrónico">
            <input type="email" disabled value={usuario.email} className="input font-mono" />
          </Campo>
          <Campo etiqueta="Rol">
            <span className="flex items-center rounded border border-border bg-body px-3 py-2 font-mono text-[13px] uppercase tracking-[0.04em] text-main">
              {usuario.rol === 'admin' ? 'Administrador' : 'Técnico'}
            </span>
          </Campo>
        </div>
      </Seccion>

      <SeccionPassword />
      <SeccionNotificaciones usuario={usuario} />
      {sesion?.rol === 'admin' && <SmtpEmpresa />}
      <SeccionAgente />
    </div>
  );
}
