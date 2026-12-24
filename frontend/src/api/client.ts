import { apiBaseUrl } from "@/lib/env";

/** A failed API call. `status` is 0 when the server could not be reached at all. */
export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }

  get isNetworkError(): boolean {
    return this.status === 0;
  }
}

/** FastAPI returns `{detail: string}`, or `{detail: [{msg, loc}]}` for validation errors. */
function detailMessage(body: unknown): string | null {
  if (!body || typeof body !== "object" || !("detail" in body)) return null;
  const { detail } = body as { detail: unknown };
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((d) =>
        d && typeof d === "object" && "msg" in d ? String(d.msg) : null,
      )
      .filter(Boolean);
    if (messages.length) return messages.join("; ");
  }
  return null;
}

export const NETWORK_ERROR_MESSAGE =
  "Can't reach the CineScope API. Check that the backend is running and try again.";

/** fetch() against `${VITE_API_URL}/api` with JSON in and out; throws ApiError. */
export async function apiFetch<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (init.body !== undefined && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(`${apiBaseUrl}${path}`, { ...init, headers });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError")
      throw error;
    throw new ApiError(0, NETWORK_ERROR_MESSAGE);
  }

  const text = await response.text();
  let body: unknown = null;
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = text;
    }
  }

  if (!response.ok) {
    const message =
      detailMessage(body) ??
      `Request failed (${response.status} ${response.statusText})`.trim();
    throw new ApiError(response.status, message);
  }
  return body as T;
}

/** For TanStack Query: don't retry client errors (4xx); retry other failures once. */
export function shouldRetry(failureCount: number, error: unknown): boolean {
  if (error instanceof ApiError && error.status >= 400 && error.status < 500)
    return false;
  return failureCount < 1;
}
