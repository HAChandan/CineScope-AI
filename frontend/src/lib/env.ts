/** Typed access to the build-time environment (the only place that reads import.meta.env). */

function readApiUrl(): string {
  const value: unknown = import.meta.env.VITE_API_URL;
  const url =
    typeof value === "string" && value.trim()
      ? value.trim()
      : "http://localhost:8000";
  return url.replace(/\/+$/, "");
}

export const env = {
  /** Backend origin, e.g. http://localhost:8000 (no trailing slash). */
  apiUrl: readApiUrl(),
} as const;

/** Base URL of the REST API: `${VITE_API_URL}/api`. */
export const apiBaseUrl = `${env.apiUrl}/api`;
