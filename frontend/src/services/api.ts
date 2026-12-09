import axios from 'axios';

const api = axios.create({
  baseURL: `${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'}/api`,
});

// Interceptor que inyecta el JWT en cada petición saliente automáticamente
api.interceptors.request.use((config) => {
  if (typeof window !== 'undefined') {
    const token = localStorage.getItem('token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
  }
  return config;
});

/**
 * Extrae un mensaje legible de un error de la API.
 * FastAPI devuelve `detail` como texto (HTTPException) o como lista de errores (validación 422).
 */
export const extraerMensajeError = (err: unknown, porDefecto: string): string => {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    const mensajes = detail
      .map((d) => (typeof d?.msg === 'string' ? d.msg.replace(/^Value error, /, '') : null))
      .filter(Boolean);
    if (mensajes.length > 0) return mensajes.join(' · ');
  }
  return porDefecto;
};

export default api;
