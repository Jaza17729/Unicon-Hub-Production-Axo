const env = import.meta.env || {};
export const API_URL = (env.VITE_API_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');
const accounts = (env.VITE_FOUNDATHYON_ACCOUNTS_URL || 'https://foundathyon.com/services/accounts').replace(/\/$/, '');
const publishableKey = env.VITE_FOUNDATHYON_PUBLISHABLE_KEY || '';
export const accountsConfigured = Boolean(publishableKey);
let accessToken = '', refreshToken = '', refreshPromise;

export class ApiError extends Error {
  constructor(message, status = 0) { super(message); this.status = status; }
}
export function clearSession() { accessToken = ''; refreshToken = ''; }
export function operationId(prefix = 'ui') { return `${prefix}-${crypto.randomUUID()}`; }

async function jsonFetch(url, options = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 15000);
  try {
    const response = await fetch(url, { ...options, signal: controller.signal, cache: 'no-store', redirect: 'error' });
    const data = response.status === 204 ? null : await response.json().catch(() => null);
    if (!response.ok) {
      const message = response.status === 401 ? 'Tu sesión no es válida o expiró. Inicia sesión de nuevo.'
        : response.status === 403 ? 'Tu cuenta no tiene permiso para esta acción.'
        : typeof data?.error?.message === 'string' ? data.error.message : `No se pudo completar la solicitud (${response.status}).`;
      throw new ApiError(message, response.status);
    }
    return data;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    throw new ApiError('No se pudo conectar con el servicio. Revisa la conexión y vuelve a intentar.');
  } finally { clearTimeout(timer); }
}

export async function api(path, { method = 'GET', body, retry = true } = {}) {
  try {
    return await jsonFetch(`${API_URL}${path}`, { method,
      headers: { ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}), ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}) },
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}) });
  } catch (error) {
    if (error.status === 401 && refreshToken && retry) {
      refreshPromise ||= jsonFetch(`${accounts}/api/v1/refresh-jwt`, { headers: { Authorization: `Bearer ${refreshToken}` } })
        .then(acceptTokens).finally(() => { refreshPromise = undefined; });
      try { await refreshPromise; } catch { clearSession(); throw error; }
      return api(path, { method, body, retry: false });
    }
    throw error;
  }
}
function acceptTokens(response) {
  const data = response?.data;
  if (!data?.access_token) throw new ApiError('Revisa tu correo y completa la activación de Accounts antes de iniciar sesión.');
  accessToken = data.access_token; refreshToken = data.refresh_token || '';
}
export async function demoLogin(token) {
  clearSession();
  const health = await api('/health');
  if (health.authentication !== 'mock') throw new ApiError('Este servidor requiere Accounts; el modo demo está deshabilitado.');
  accessToken = token;
  try { return await api('/api/v1/me'); } catch (error) { clearSession(); throw error; }
}
export async function accountLogin(email, password, register = false) {
  clearSession();
  if (!publishableKey || publishableKey.startsWith('sk_')) throw new ApiError('Accounts aún no tiene una clave publicable configurada.');
  if (!accounts.startsWith('https://')) throw new ApiError('Accounts debe usar HTTPS.');
  const response = await jsonFetch(`${accounts}/api/v1/emails/${register ? 'signup' : 'signin'}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json', 'X-API-Key': publishableKey }, body: JSON.stringify({ email, password }) });
  acceptTokens(response);
  try { return await api('/api/v1/me'); } catch (error) { clearSession(); throw error; }
}
export const routes = {
  me: '/api/v1/me', progress: '/api/v1/me/progress', skills: '/api/v1/skills',
  recommendation: '/api/v1/me/recommendations', lessons: '/api/v1/lessons',
  diagnostics: '/api/v1/diagnostics', classrooms: '/api/v1/classrooms', assignments: '/api/v1/me/assignments',
};
