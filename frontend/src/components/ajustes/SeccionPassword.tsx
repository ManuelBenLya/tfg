"use client";

import { useState } from 'react';
import { Lock } from 'lucide-react';

import { Aviso, Campo, Seccion, claseBotonPrincipal, claseInput } from './Seccion';
import { extraerMensajeError } from '@/services/api';
import { cambiarPassword } from '@/services/authService';
import { actualizarToken } from '@/services/sesion';

export default function SeccionPassword() {
  const [actual, setActual] = useState('');
  const [nueva, setNueva] = useState('');
  const [repetida, setRepetida] = useState('');
  const [guardando, setGuardando] = useState(false);
  const [aviso, setAviso] = useState<{ tipo: 'ok' | 'error'; texto: string }>({ tipo: 'ok', texto: '' });

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (nueva !== repetida) {
      setAviso({ tipo: 'error', texto: 'Las dos contraseñas nuevas no coinciden.' });
      return;
    }
    setGuardando(true);
    setAviso({ tipo: 'ok', texto: '' });
    try {
      const { access_token } = await cambiarPassword(actual, nueva);
      // El backend cierra el resto de sesiones y devuelve un token nuevo para esta
      actualizarToken(access_token);
      setActual('');
      setNueva('');
      setRepetida('');
      setAviso({ tipo: 'ok', texto: 'Contraseña cambiada. Se han cerrado tus sesiones en otros dispositivos.' });
    } catch (err) {
      setAviso({ tipo: 'error', texto: extraerMensajeError(err, 'No se pudo cambiar la contraseña.') });
    } finally {
      setGuardando(false);
    }
  };

  return (
    <Seccion icono={Lock} titulo="Contraseña" subtitulo="Cambia tu contraseña de acceso (por ejemplo, la temporal que te dio tu administrador).">
      <form onSubmit={handleSubmit} className="flex flex-col gap-4">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <Campo etiqueta="Contraseña actual">
            <input type="password" required autoComplete="current-password" value={actual} onChange={(e) => setActual(e.target.value)} className={claseInput} />
          </Campo>
          <Campo etiqueta="Nueva contraseña">
            <input type="password" required minLength={8} autoComplete="new-password" placeholder="Mínimo 8 caracteres" value={nueva} onChange={(e) => setNueva(e.target.value)} className={claseInput} />
          </Campo>
          <Campo etiqueta="Repite la nueva">
            <input type="password" required minLength={8} autoComplete="new-password" value={repetida} onChange={(e) => setRepetida(e.target.value)} className={claseInput} />
          </Campo>
        </div>
        <Aviso tipo={aviso.tipo} texto={aviso.texto} />
        <button type="submit" disabled={guardando} className={claseBotonPrincipal}>
          {guardando ? 'Guardando...' : 'Cambiar contraseña'}
        </button>
      </form>
    </Seccion>
  );
}
