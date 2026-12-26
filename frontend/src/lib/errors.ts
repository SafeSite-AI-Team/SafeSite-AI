import axios from 'axios';

interface BackendErrorEnvelope {
  error?: {
    code?: string;
    message?: string;
    request_id?: string;
    detail?: unknown;
  };
  detail?: unknown;
}

export function extractErrorMessage(err: unknown, fallback = 'An unexpected error occurred.'): string {
  if (axios.isAxiosError(err)) {
    const data = err.response?.data as BackendErrorEnvelope | undefined;
    if (data?.error?.message) {
      if (typeof data.error.detail === 'string' && data.error.detail.trim()) {
        return `${data.error.message} ${data.error.detail}`;
      }
      if (Array.isArray(data.error.detail) && data.error.detail.length > 0) {
        const first = data.error.detail[0] as { msg?: string; loc?: unknown[] };
        if (first?.msg) {
          const field = Array.isArray(first.loc) ? first.loc.slice(1).join('.') : '';
          return field ? `${field}: ${first.msg}` : first.msg;
        }
      }
      return data.error.message;
    }
    if (typeof data?.detail === 'string') {
      return data.detail;
    }
    if (err.code === 'ERR_NETWORK') {
      return 'Unable to reach the SafeSite AI backend server. Check that FastAPI is running.';
    }
    return err.message || fallback;
  }
  if (err instanceof Error && err.message) {
    return err.message;
  }
  return fallback;
}
