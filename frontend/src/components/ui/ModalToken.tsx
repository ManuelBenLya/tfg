"use client";

import { KeyRound } from 'lucide-react';

import BloqueConfiguracionAgente from './BloqueConfiguracionAgente';
import Modal from './Modal';

/** Muestra el token recién regenerado de un servidor. */
export default function ModalToken({ nombreServidor, token, onClose }: { nombreServidor: string; token: string; onClose: () => void }) {
  return (
    <Modal titulo={`Nuevo token · ${nombreServidor}`} icono={KeyRound} onClose={onClose}>
      <div className="flex flex-col gap-5">
        <p className="text-sm text-text">
          El token anterior ha dejado de funcionar. Abre <strong className="text-title">Configurar Agente</strong> en ese servidor y pega el nuevo.
        </p>
        <BloqueConfiguracionAgente token={token} />
        <button onClick={onClose} className="btn-primario w-full">Hecho</button>
      </div>
    </Modal>
  );
}
