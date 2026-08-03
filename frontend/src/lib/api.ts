/**
 * The single door to the backend (AGENTS §8 frontend): no component calls `fetch` directly.
 *
 * Everything the API contract in 07-API-Specification.md §1 implies lives here, once:
 *
 * - the `{ data, meta }` success envelope is unwrapped, so screens never index into `data`;
 * - the `{ error: { code, message } }` envelope becomes an `ApiError` carrying the code, so a
 *   screen can branch on `RESOURCE_NOT_FOUND` without parsing strings;
 * - anything that is *not* the documented envelope (a proxy's HTML 502, a dropped connection)
 *   still surfaces as an `ApiError`, because a dashboard that throws a raw `TypeError` shows a
 *   blank page instead of a message;
 * - a 401 triggers exactly one refresh-and-replay, then gives up.
 *
 * The token lives in `localStorage`, which is readable by any script on the page. That is a
 * deliberate MVP trade-off, not an oversight: the alternative (httpOnly cookie) needs a
 * same-site backend or a CSRF scheme, and 15 §5 already parks SSO/2FA for the same review.
 */

export type ApiMeta = { page?: number; per_page?: number; total?: number };

export type ApiResult<T> = { data: T; meta: ApiMeta };

export type Session = { accessToken: string; refreshToken: string };

const SESSION_KEY = "resto.session";

export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  readonly details: unknown[];

  constructor(status: number, code: string, message: string, details: unknown[] = []) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }

  /** True when the row is missing *or* outside the caller's scope — the API cannot tell us
   * which, by design (07 §1), so the UI must not claim to know either. */
  get isNotFound(): boolean {
    return this.status === 404;
  }
}

export function apiBaseUrl(): string {
  return process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
}

/* ------------------------------------------------------------------ session */

export function readSession(): Session | null {
  if (typeof window === "undefined") return null;
  const raw = window.localStorage.getItem(SESSION_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as Session;
  } catch {
    // A corrupted entry must not lock the user out of the login screen forever.
    window.localStorage.removeItem(SESSION_KEY);
    return null;
  }
}

export function storeSession(session: Session): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(SESSION_KEY, JSON.stringify(session));
}

export function clearSession(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(SESSION_KEY);
}

/* ------------------------------------------------------------------ request */

export type QueryValue = string | number | boolean | null | undefined;

export type ApiRequest = {
  method?: string;
  body?: unknown;
  query?: Record<string, QueryValue>;
  /** Set on the refresh call itself, so a failed refresh cannot recurse into another one. */
  skipAuthRefresh?: boolean;
  signal?: AbortSignal;
};

function buildUrl(path: string, query?: Record<string, QueryValue>): string {
  const url = new URL(`${apiBaseUrl()}/api/v1${path}`);
  for (const [key, value] of Object.entries(query ?? {})) {
    // Empty strings are dropped rather than sent: `?q=` is a filter the user did not ask for.
    if (value === null || value === undefined || value === "") continue;
    url.searchParams.set(key, String(value));
  }
  return url.toString();
}

async function parseBody(response: Response): Promise<unknown> {
  if (response.status === 204) return null;
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
}

function toApiError(status: number, body: unknown): ApiError {
  const envelope = (body as { error?: { code?: string; message?: string; details?: unknown[] } })
    ?.error;
  if (envelope?.code) {
    return new ApiError(
      status,
      envelope.code,
      envelope.message ?? "Terjadi kesalahan.",
      envelope.details ?? [],
    );
  }
  // Not our envelope — something between us and the API answered. Say so plainly rather than
  // inventing a domain code the backend never emitted.
  return new ApiError(status, "INTERNAL_ERROR", `Permintaan gagal (HTTP ${status}).`);
}

async function refreshSession(): Promise<boolean> {
  const session = readSession();
  if (!session) return false;
  try {
    const result = await apiFetch<{ access_token: string; refresh_token: string }>(
      "/auth/refresh",
      { method: "POST", body: { refresh_token: session.refreshToken }, skipAuthRefresh: true },
    );
    storeSession({
      accessToken: result.data.access_token,
      refreshToken: result.data.refresh_token,
    });
    return true;
  } catch {
    // The refresh token is spent or revoked: drop the session so the UI routes to login
    // instead of retrying forever.
    clearSession();
    return false;
  }
}

export async function apiFetch<T = unknown>(
  path: string,
  request: ApiRequest = {},
): Promise<ApiResult<T>> {
  const { method = "GET", body, query, skipAuthRefresh, signal } = request;

  const send = async (): Promise<Response> => {
    const headers = new Headers();
    const session = readSession();
    if (session) headers.set("Authorization", `Bearer ${session.accessToken}`);
    if (body !== undefined) headers.set("Content-Type", "application/json");
    return fetch(buildUrl(path, query), {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  };

  let response: Response;
  try {
    response = await send();
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
    throw new ApiError(0, "NETWORK_ERROR", "Tidak bisa menghubungi server.");
  }

  if (response.status === 401 && !skipAuthRefresh && readSession()) {
    if (await refreshSession()) {
      try {
        response = await send();
      } catch {
        throw new ApiError(0, "NETWORK_ERROR", "Tidak bisa menghubungi server.");
      }
    }
  }

  const parsed = await parseBody(response);
  if (!response.ok) throw toApiError(response.status, parsed);

  const envelope = parsed as { data?: T; meta?: ApiMeta } | null;
  return { data: (envelope?.data ?? null) as T, meta: envelope?.meta ?? {} };
}
