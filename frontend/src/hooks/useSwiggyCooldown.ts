import { useSyncExternalStore } from "react";
import { useCountdown } from "@/hooks/useCountdown";
import { getSwiggyCooldownUntil, subscribeSwiggyCooldown } from "@/utils/swiggyCooldown";

// Seconds left in the Swiggy rate-limit pause (0 when there is none), ticking once a second.
export function useSwiggyCooldown(): number {
  const until = useSyncExternalStore(subscribeSwiggyCooldown, getSwiggyCooldownUntil);
  // A pause that already ended simply counts as 0 (useCountdown never goes below zero).
  const left = useCountdown(until > 0 ? new Date(until).toISOString() : null);
  return left ?? 0;
}
