import api, { descargarFichero } from './api';

export type CategoriaAuditoria = 'configuracion' | 'alertas' | 'accesos' | 'informes';

export interface CambioAuditoria {
  campo: string;
  antes: unknown;
  despues: unknown;
}

/** Quién hizo qué, cuándo y desde qué IP (solo lo ven los administradores). */
export interface RegistroAuditoria {
  id: number;
  momento: string;
  usuario_email: string | null;
  categoria: CategoriaAuditoria;
  accion: string;
  accion_texto: string;
  objetivo_tipo: string | null;
  objetivo_id: string | null;
  objetivo_nombre: string | null;
  detalle: string;
  cambios: CambioAuditoria[] | null;
  ip: string | null;
}

export interface PaginaAuditoria {
  total: number;
  registros: RegistroAuditoria[];
}

export interface FiltrosAuditoria {
  categoria?: CategoriaAuditoria;
  usuario?: string;
  servidor_id?: string;
  desde?: string; // ISO, incluido
  hasta?: string; // ISO, sin incluir
  q?: string;
}

const sinVacios = (filtros: FiltrosAuditoria) => Object.fromEntries(Object.entries(filtros).filter(([, valor]) => valor));

export const getAuditoria = async (filtros: FiltrosAuditoria, limite: number, desplazamiento: number): Promise<PaginaAuditoria> => {
  const response = await api.get<PaginaAuditoria>('/auditoria/', {
    params: { ...sinVacios(filtros), limite, desplazamiento },
  });
  return response.data;
};

export const exportarAuditoria = (filtros: FiltrosAuditoria) =>
  descargarFichero('/auditoria/exportar', sinVacios(filtros), 'Auditoria.csv');
