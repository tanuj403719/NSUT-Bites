import { isAxiosError } from "axios";

// One plain-language shape for every failed request, so pages never show raw server text or stack traces.
export type ApiErrorKind =
  | "network"
  | "expired-session"
  | "swiggy-not-connected"
  | "swiggy-reconnect"
  | "provider-timeout"
  | "provider-unavailable"
  | "validation"
  | "conflict"
  | "cooldown"
  | "forbidden"
  | "not-found"
  | "unknown";

export interface ApiError {
  kind: ApiErrorKind;
  status: number | null;
  code: string | null;
  message: string;
  retryAfterSeconds: number | null;
}

// Friendly text for the backend's reason codes (the backend message is used when a code is not listed here).
const CODE_MESSAGES: Record<string, string> = {
  SWIGGY_CONNECTION_REQUIRED: "Connect your Swiggy account to see this.",
  CAMPUS_DROP_FULL: "This Campus Drop is full.",
  BOOKING_CUTOFF_PASSED: "Booking has closed for this drop.",
  NOT_JOINED: "Join this Campus Drop first, then choose your food.",
  BASKET_EMPTY: "Add at least one dish before confirming.",
  MENU_ITEM_UNAVAILABLE: "One of those dishes is unavailable right now.",
  MENU_ITEM_NOT_IN_THIS_DROP: "One of those dishes is not on this drop's menu.",
  OPERATOR_REQUIRED: "Only campus operators can do this.",
  CAMPUS_DROP_NOT_FOUND: "That Campus Drop could not be found.",
  SELF_VOTE_NOT_ALLOWED: "You can't mark your own review as helpful.",
};

// Reads the "detail" of a FastAPI error, which can be a string, {code, message} or a validation list.
function readDetail(detail: unknown): { code: string | null; message: string | null } {
  if (typeof detail === "string") return { code: null, message: detail };
  if (Array.isArray(detail)) {
    const first = detail[0] as { msg?: string; loc?: unknown[] } | undefined;
    const field = Array.isArray(first?.loc) ? String(first?.loc[first.loc.length - 1] ?? "") : "";
    const message = first?.msg ? `${field && field !== "body" ? `${field}: ` : ""}${first.msg}` : null;
    return { code: "VALIDATION_ERROR", message };
  }
  if (detail && typeof detail === "object") {
    const record = detail as { code?: unknown; message?: unknown };
    return {
      code: typeof record.code === "string" ? record.code : null,
      message: typeof record.message === "string" ? record.message : null,
    };
  }
  return { code: null, message: null };
}

// Turns anything thrown by a request into an ApiError with a message a student can act on.
export function toApiError(error: unknown): ApiError {
  if (!isAxiosError(error)) {
    return { kind: "unknown", status: null, code: null, message: "Something went wrong. Please try again.", retryAfterSeconds: null };
  }
  if (!error.response) {
    return { kind: "network", status: null, code: null, message: "Can't reach NSUT Bites right now. Check your connection and try again.", retryAfterSeconds: null };
  }
  const status = error.response.status;
  const { code, message } = readDetail((error.response.data as { detail?: unknown } | undefined)?.detail);
  const friendly = (code && CODE_MESSAGES[code]) || message || "Something went wrong. Please try again.";
  const base = { status, code, retryAfterSeconds: null as number | null };

  if (status === 401) return { ...base, kind: "expired-session", message: "Your session has ended. Please log in again." };
  if (code === "SWIGGY_CONNECTION_REQUIRED") return { ...base, kind: "swiggy-not-connected", message: CODE_MESSAGES.SWIGGY_CONNECTION_REQUIRED };
  if (status === 503) return { ...base, kind: "swiggy-reconnect", message: "Swiggy needs you to reconnect your account." };
  if (status === 504) return { ...base, kind: "provider-timeout", message: "Swiggy took too long to answer. Please try again." };
  if (status === 502) return { ...base, kind: "provider-unavailable", message: "Swiggy is unavailable right now. Please try again in a moment." };
  if (status === 429) {
    const header = Number(error.response.headers?.["retry-after"]);
    return { ...base, kind: "cooldown", message: friendly, retryAfterSeconds: Number.isFinite(header) && header > 0 ? header : null };
  }
  if (status === 422) return { ...base, kind: "validation", message: friendly };
  if (status === 409) return { ...base, kind: "conflict", message: friendly };
  if (status === 403) return { ...base, kind: "forbidden", message: friendly };
  if (status === 404) return { ...base, kind: "not-found", message: friendly };
  return { ...base, kind: "unknown", message: status >= 500 ? "The server had a problem. Please try again." : friendly };
}
