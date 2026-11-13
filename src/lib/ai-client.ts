/**
 * Thin client for the Python AI service.
 *
 * Only used when `AI_PROVIDER=python`; the Genkit flows remain the default.
 * The server action keeps doing validation, rate limiting, retries and
 * user-friendly error mapping — this module just moves bytes.
 *
 * Contract: POST `${AI_API_URL}${path}` with a Bearer token, JSON in/out,
 * hard 25s timeout (the Python side caps itself below that so it can answer
 * with a real error instead of the socket dying first).
 */

/** Paths exposed by the AI service (`ai-service/app/routes/*`). */
export const AI_ROUTES = {
  recommendation: '/v1/recommendation',
  funFact: '/v1/fun-fact',
  poster: '/v1/poster',
} as const;

/**
 * Non-2xx response from the AI service. `status` is the HTTP status and `code`
 * is the service's machine-readable code (`UPSTREAM`, `INVALID_INPUT`, ...)
 * when it was included in the body.
 */
export class AiServiceError extends Error {
  constructor(
    public readonly status: number,
    public readonly code?: string
  ) {
    super(`AI service request failed (${status}${code ? ` ${code}` : ''})`);
    this.name = 'AiServiceError';
  }
}

/** True when the Python provider is selected (anything else = local Genkit). */
export function isPythonAiEnabled(): boolean {
  return (process.env.AI_PROVIDER ?? 'local').trim().toLowerCase() === 'python';
}

function getBaseUrl(): string {
  const url = (process.env.AI_API_URL ?? '').trim();
  if (!url) {
    // Missing configuration is a server-side mistake: name the variable, never
    // a value. Callers surface this through friendlyError.
    throw new AiServiceError(0, 'UNCONFIGURED');
  }
  return url.replace(/\/+$/, '');
}

interface CallOptions {
  /** Route path, e.g. AI_ROUTES.funFact. */
  path: string;
  body: unknown;
}

/** Hard cap for one call; the Python side answers below this. */
const TIMEOUT_MS = 25_000;

export async function callAiService<T>({ path, body }: CallOptions): Promise<T> {
  const token = (process.env.AI_API_TOKEN ?? '').trim();

  const response = await fetch(`${getBaseUrl()}${path}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(TIMEOUT_MS),
    cache: 'no-store',
  });

  if (!response.ok) {
    let code: string | undefined;
    try {
      const payload = (await response.json()) as { error?: { code?: string } };
      code = payload?.error?.code;
    } catch {
      // Non-JSON error body (proxy/gateway) — status alone is enough.
    }
    throw new AiServiceError(response.status, code);
  }

  return (await response.json()) as T;
}
