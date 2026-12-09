import api from './api';
import type { ConfiguracionSmtp, Mensaje, Rol, Usuario, UsuarioResumen } from './tipos';

interface RespuestaToken {
  access_token: string;
  token_type: string;
}

export const loginAPI = async (email: string, password: string): Promise<RespuestaToken> => {
  // OAuth2 requiere application/x-www-form-urlencoded con campo "username"
  const formData = new URLSearchParams();
  formData.append('username', email);
  formData.append('password', password);

  const response = await api.post<RespuestaToken>('/usuarios/login', formData, {
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
  });
  return response.data;
};

export const getMeAPI = async (token?: string): Promise<Usuario> => {
  const headers = token ? { Authorization: `Bearer ${token}` } : undefined;
  const response = await api.get<Usuario>('/usuarios/me', { headers });
  return response.data;
};

export const getEmpleados = async (): Promise<UsuarioResumen[]> => {
  const response = await api.get<UsuarioResumen[]>('/usuarios/empleados');
  return response.data;
};

export const crearEmpleado = async (data: { email: string; password: string; rol: Rol }): Promise<Mensaje> => {
  const response = await api.post<Mensaje>('/usuarios/empleados', data);
  return response.data;
};

export const eliminarEmpleado = async (empleadoId: string): Promise<Mensaje> => {
  const response = await api.delete<Mensaje>(`/usuarios/empleados/${empleadoId}`);
  return response.data;
};

export const restablecerPasswordEmpleado = async (empleadoId: string, passwordNueva: string): Promise<Mensaje> => {
  const response = await api.put<Mensaje>(`/usuarios/empleados/${empleadoId}/password`, { password_nueva: passwordNueva });
  return response.data;
};

export const actualizarAjustes = async (data: {
  discord_webhook?: string;
  slack_webhook?: string;
  recibir_alertas_email?: boolean;
}): Promise<Mensaje> => {
  const response = await api.put<Mensaje>('/usuarios/ajustes', data);
  return response.data;
};

/** Devuelve un token nuevo: el resto de sesiones del usuario quedan cerradas. */
export const cambiarPassword = async (passwordActual: string, passwordNueva: string): Promise<RespuestaToken> => {
  const response = await api.put<RespuestaToken>('/usuarios/me/password', {
    password_actual: passwordActual,
    password_nueva: passwordNueva,
  });
  return response.data;
};

export const solicitarRecuperacion = async (email: string): Promise<Mensaje> => {
  const response = await api.post<Mensaje>('/usuarios/recuperar-password', { email });
  return response.data;
};

export const restablecerPassword = async (token: string, passwordNueva: string): Promise<Mensaje> => {
  const response = await api.post<Mensaje>('/usuarios/restablecer-password', { token, password_nueva: passwordNueva });
  return response.data;
};

export const getSmtpEmpresa = async (): Promise<ConfiguracionSmtp> => {
  const response = await api.get<ConfiguracionSmtp>('/usuarios/empresa/smtp');
  return response.data;
};

export const guardarSmtpEmpresa = async (data: {
  smtp_host: string;
  smtp_port: number | null;
  smtp_user: string;
  smtp_password: string;
  smtp_from: string;
}): Promise<Mensaje> => {
  const response = await api.put<Mensaje>('/usuarios/empresa/smtp', data);
  return response.data;
};

export const probarSmtpEmpresa = async (): Promise<Mensaje> => {
  const response = await api.post<Mensaje>('/usuarios/empresa/smtp/prueba');
  return response.data;
};
