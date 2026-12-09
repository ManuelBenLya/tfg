// URL base del backend (sin /api). En Vercel se define con NEXT_PUBLIC_API_URL.
export const API_BASE = (process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000').replace(/\/+$/, '');

// Dirección exacta que hay que pegar en el agente de monitorización
export const URL_METRICAS_AGENTE = `${API_BASE}/api/metricas/`;

// Código fuente del agente (instrucciones de instalación en su README)
export const URL_CODIGO_AGENTE = 'https://github.com/ManuelBenLya/tfg/tree/main/agente';

export const NOMBRE_PRODUCTO = 'SMI';
