import axios from "axios";
import { env } from "@/config/env";
import { readSession } from "@/services/session";
import { toApiError } from "@/utils/errors";
import { noteSwiggyCooldown } from "@/utils/swiggyCooldown";

// The one HTTP client for the whole app. It always calls the same origin ("/api/v1"); the Vite proxy
// forwards to the backend, so no backend address or secret is ever bundled into the browser code.
export const apiClient = axios.create({ baseURL: env.apiBaseUrl, timeout: 45_000 });

let onUnauthorized: (() => void) | null = null;

// Lets the auth context decide what happens when an authenticated request gets 401 (session expired).
export function setUnauthorizedHandler(handler: (() => void) | null): void {
  onUnauthorized = handler;
}

// Adds "Authorization: Bearer <token>" to every request while a session exists.
apiClient.interceptors.request.use((config) => {
  const session = readSession();
  if (session) config.headers.set("Authorization", `Bearer ${session.token}`);
  return config;
});

// A 401 on a request that carried a token means the session ended: hand over to the auth context once.
// (A wrong password on the login form also returns 401, but that request carries no token, so it is ignored.)
// A Swiggy rate limit (429 SWIGGY_RATE_LIMITED) starts the shared on-screen pause, wherever it happened.
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    const headers = error?.config?.headers;
    const sentToken = Boolean(typeof headers?.get === "function" ? headers.get("Authorization") : headers?.Authorization);
    if (error?.response?.status === 401 && sentToken && onUnauthorized) onUnauthorized();
    const apiError = toApiError(error);
    if (apiError.kind === "provider-rate-limited") noteSwiggyCooldown(apiError.retryAfterSeconds);
    return Promise.reject(error);
  },
);
