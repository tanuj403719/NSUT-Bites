import { Timer } from "lucide-react";
import { useCountdown } from "@/hooks/useCountdown";
import { formatCountdown } from "@/utils/time";
import { cn } from "@/utils/cn";

// A live countdown to the booking cutoff (display only; the backend's status decides what is allowed).
export function Countdown({ cutoffIso, bookingOpen, onReachZero, className }: { cutoffIso: string; bookingOpen: boolean; onReachZero?: () => void; className?: string }) {
  const secondsLeft = useCountdown(bookingOpen ? cutoffIso : null, onReachZero);
  if (!bookingOpen || secondsLeft === null || secondsLeft <= 0) {
    return <span className={cn("inline-flex items-center gap-1.5 text-sm font-semibold text-ink-2", className)}><Timer className="size-4" aria-hidden />Booking closed</span>;
  }
  const urgent = secondsLeft < 15 * 60;
  return (
    <span className={cn("inline-flex items-center gap-1.5 text-sm font-semibold", urgent ? "text-orange-ink" : "text-ink", className)}>
      <Timer className="size-4" aria-hidden />
      <span>Closes in <span className="tabular">{formatCountdown(secondsLeft)}</span></span>
    </span>
  );
}
