import { isAxiosError } from "axios";

// Decides whether React Query should automatically repeat a failed request.
// It retries ONCE, and only when no answer arrived at all (a network blip or a timeout).
// Any answer from our backend is final, 5xx included: those errors come from deterministic checks
// (for example Swiggy refusing a request, or a reply we cannot read), and each repeat would open a
// fresh Swiggy session for nothing. The error screen's "Try again" button lets the student retry.
export function shouldRetry(failureCount: number, error: unknown): boolean {
  if (failureCount >= 1) return false;
  if (!isAxiosError(error)) return false;
  return !error.response;
}
