const rawUrl = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim();

export const API_BASE_URL = (rawUrl && rawUrl.length > 0 ? rawUrl : 'http://127.0.0.1:8000/api/v1').replace(
  /\/+$/,
  '',
);

export const AUTH_TOKEN_STORAGE_KEY = 'safesite_ai_access_token';
