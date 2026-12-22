import { useEffect, useState } from "react";

// Seconds left until `targetIso`, ticking once a second (for DISPLAY only; the backend decides when booking
// is really closed). Calls `onReachZero` once when the time runs out, e.g. to refresh from the backend.
export function useCountdown(targetIso: string | null | undefined, onReachZero?: () => void): number | null {
  const target = targetIso ? new Date(targetIso).getTime() : null;
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    if (target === null || target <= Date.now()) return;
    const timer = window.setInterval(() => {
      const current = Date.now();
      setNow(current);
      if (current >= target) {
        window.clearInterval(timer);
        onReachZero?.();
      }
    }, 1000);
    return () => window.clearInterval(timer);
    // onReachZero is intentionally not a dependency: a new callback each render must not restart the timer.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [target]);

  if (target === null) return null;
  return Math.max(0, Math.round((target - now) / 1000));
}
