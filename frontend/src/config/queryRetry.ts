import { isAxiosError, isCancel } from "axios";

// Decides whether React Query should automatically repeat a failed request.
// It retries ONCE, and only when no answer arrived at all (a network blip or a timeout).
// Any answer from our backend is final, 5xx included: those errors come from deterministic checks
// (for example Swiggy refusing a request, or a reply we cannot read), and each repeat would cost another
// Swiggy call for nothing. A request we cancelled ourselves (page left, newer search) is never repeated.
// The error screen's "Try again" button lets the student retry.
export function shouldRetry(failureCount: number, error: unknown): boolean {
  if (failureCount >= 1) return false;
  if (isCancel(error)) return false;
  if (!isAxiosError(error)) return false;
  if (error.code === "ERR_CANCELED") return false;
  return !error.response;
}
