import type { AuthSession } from "../types";

const SESSION_KEY = "cerpa_session_v1";

// Uses same-origin reverse proxy relative to Vite base ("/" locally, "/cerpa/" on VPS).
// Zero environment secrets or internal URLs baked into the bundle.
const API_BASE = `${import.meta.env.BASE_URL}api/v1`;

export function loadStoredSession(): AuthSession | null {
  try {
    const raw = sessionStorage.getItem(SESSION_KEY);
    return raw ? (JSON.parse(raw) as AuthSession) : null;
  } catch {
    return null;
  }
}

export function saveStoredSession(session: AuthSession | null): void {
  if (!session) {
    sessionStorage.removeItem(SESSION_KEY);
    return;
  }
  sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function refreshSession(refreshToken: string): Promise<AuthSession | null> {
  const resp = await fetch(`${API_BASE}/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refreshToken })
  });
  if (!resp.ok) {
    return null;
  }
  const updated = (await resp.json()) as AuthSession;
  saveStoredSession(updated);
  return updated;
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  retry = true
): Promise<T> {
  const session = loadStoredSession();
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  if (session?.access_token) {
    headers.set("Authorization", `Bearer ${session.access_token}`);
  }

  const resp = await fetch(`${API_BASE}${path}`, { ...options, headers });

  if (resp.status === 401 && retry && session?.refresh_token) {
    const renewed = await refreshSession(session.refresh_token);
    if (renewed) {
      return apiRequest<T>(path, options, false);
    }
    saveStoredSession(null);
  }

  if (!resp.ok) {
    let message = "Falha ao comunicar com o servidor.";
    try {
      const data = (await resp.json()) as { detail?: string };
      if (data.detail) {
        message = data.detail;
      }
    } catch {
      // Keep generic pt-BR message
    }
    throw new ApiError(resp.status, message);
  }

  if (resp.status === 204) {
    return undefined as T;
  }
  return (await resp.json()) as T;
}
