/**
 * Shared HTTP helper. Every request goes through the API gateway under /api,
 * so there is no CORS setup and no direct access to internal services.
 */

export const API_BASE = '/api';

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
    public readonly body?: unknown,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

const DEFAULT_TIMEOUT_MS = 8_000;

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), DEFAULT_TIMEOUT_MS);

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: {
        Accept: 'application/json',
        ...(init.body ? { 'Content-Type': 'application/json' } : {}),
        ...init.headers,
      },
      signal: init.signal ?? controller.signal,
    });
  } catch (err) {
    const reason =
      err instanceof DOMException && err.name === 'AbortError' ? 'timed out' : 'failed';
    throw new ApiError(0, `Request to ${path} ${reason}`);
  } finally {
    clearTimeout(timer);
  }

  const text = await response.text();
  const body: unknown = text ? safeJson(text) : undefined;

  if (!response.ok) {
    throw new ApiError(response.status, errorMessage(body) ?? `HTTP ${response.status}`, body);
  }
  return body as T;
}

export const get = <T>(path: string) => request<T>(path);

export const put = <T>(path: string, data: unknown) =>
  request<T>(path, { method: 'PUT', body: JSON.stringify(data) });

export const post = <T>(path: string, data?: unknown) =>
  request<T>(path, {
    method: 'POST',
    body: data === undefined ? undefined : JSON.stringify(data),
  });

/** Builds "?a=1&b=2", skipping empty values. */
export function query(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') search.set(key, String(value));
  }
  const s = search.toString();
  return s ? `?${s}` : '';
}

function safeJson(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

/** FastAPI errors look like {"detail": "..."} or {"detail": [{msg: ...}]}. */
function errorMessage(body: unknown): string | undefined {
  if (body && typeof body === 'object' && 'detail' in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail) && detail[0]?.msg) return String(detail[0].msg);
  }
  return undefined;
}
