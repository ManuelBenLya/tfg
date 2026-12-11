import axios, { isAxiosError } from 'axios';

import { API_BASE } from '@/config';
import { cerrarSesion, obtenerToken } from './sesion';

const api = axios.create({
  baseURL: `${API_BASE}/api`,
  timeout: 60000, // Render gratuito puede tardar ~1 min en despertar
});

// Interceptor que inyecta el JWT en cada petición saliente automáticamente
api.interceptors.request.use((config) => {
  const token = obtenerToken();
  if (token && !config.headers.Authorization) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Si el backend rechaza el token (sesión caducada, contraseña cambiada...), se cierra la
// sesión y se vuelve al login. Antes el panel se quedaba mostrando "No se pudo conectar con la API".
api.interceptors.response.use(
  (respuesta) => respuesta,
  (error) => {
    const url = isAxiosError(error) ? error.config?.url ?? '' : '';
    const esLogin = url.includes('/usuarios/login');
    if (isAxiosError(error) && error.response?.status === 401 && !esLogin && obtenerToken()) {
      cerrarSesion();
      // Fuera de un componente no hay router: una recarga completa además limpia todo el estado
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      window.location.assign('/login?sesion=caducada');
    }
    return Promise.reject(error);
  },
);

/**
 * Extrae un mensaje legible de un error de la API.
 * FastAPI devuelve `detail` como texto (HTTPException) o como lista de errores (validación 422).
 */
export const extraerMensajeError = (err: unknown, porDefecto: string): string => {
  if (!isAxiosError(err)) return porDefecto;
  if (!err.response) return 'No se pudo conectar con el servidor. Comprueba tu conexión e inténtalo de nuevo.';

  const detail: unknown = (err.response.data as { detail?: unknown } | undefined)?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    const mensajes = detail
      .map((d: { msg?: unknown }) => (typeof d?.msg === 'string' ? d.msg.replace(/^Value error, /, '') : null))
      .filter((m): m is string => Boolean(m));
    if (mensajes.length > 0) return mensajes.join(' · ');
  }
  return porDefecto;
};

/** Pide un fichero (PDF, CSV) y lo guarda con el nombre que propone la API (Content-Disposition). */
export const descargarFichero = async (
  ruta: string,
  params: Record<string, unknown>,
  nombrePorDefecto: string,
): Promise<void> => {
  let respuesta;
  try {
    respuesta = await api.get<Blob>(ruta, { params, responseType: 'blob' });
  } catch (error) {
    // Con responseType blob, el error también llega como blob: se convierte a JSON para leer su detalle
    if (isAxiosError(error) && error.response?.data instanceof Blob) {
      try {
        error.response.data = JSON.parse(await error.response.data.text());
      } catch {
        // No era JSON: se queda el mensaje por defecto
      }
    }
    throw error;
  }
  const disposicion = respuesta.headers['content-disposition'];
  const nombre = typeof disposicion === 'string' ? /filename="([^"]+)"/.exec(disposicion)?.[1] : undefined;

  const url = window.URL.createObjectURL(respuesta.data);
  const enlace = document.createElement('a');
  enlace.href = url;
  enlace.download = nombre ?? nombrePorDefecto;
  document.body.appendChild(enlace);
  enlace.click();
  enlace.remove();
  window.URL.revokeObjectURL(url);
};

export default api;
