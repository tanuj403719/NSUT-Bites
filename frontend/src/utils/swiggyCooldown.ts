// The browser's copy of NSUT Bites' Swiggy rate-limit pause. The BACKEND enforces the pause (it refuses Swiggy
// calls and reconnects itself); this copy only lets every page show the wait and disable retry/reconnect buttons.
// It is filled from 429 SWIGGY_RATE_LIMITED answers and from GET /swiggy/status (cooldown_seconds).

let cooldownUntil = 0; // epoch milliseconds; 0 = no pause known
const listeners = new Set<() => void>();

// Remembers a pause of `seconds` from now. A pause is only ever extended here, never shortened.
export function noteSwiggyCooldown(seconds: number | null | undefined): void {
  if (!seconds || seconds <= 0) return;
  const until = Date.now() + seconds * 1000;
  if (until <= cooldownUntil) return;
  cooldownUntil = until;
  listeners.forEach((listener) => listener());
}

// When the known pause ends (epoch milliseconds), or 0 when there is none.
export function getSwiggyCooldownUntil(): number {
  return cooldownUntil;
}

// Lets React re-render when the pause changes (used with useSyncExternalStore).
export function subscribeSwiggyCooldown(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

// Forgets the pause (logout, and tests).
export function resetSwiggyCooldown(): void {
  cooldownUntil = 0;
  listeners.forEach((listener) => listener());
}
