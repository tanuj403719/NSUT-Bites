import { cn } from "@/utils/cn";

interface SeatStripProps {
  joined: number;
  target: number;
  capacity: number;
  className?: string;
  compact?: boolean;
}

// Participation as seats: one dot per place, filled for each joined student, with a "goal" marker.
// The goal is an efficiency target, NOT a minimum — the copy never says the drop needs it to go ahead.
export function SeatStrip({ joined, target, capacity, className, compact = false }: SeatStripProps) {
  const left = Math.max(0, capacity - joined);
  const seats = Array.from({ length: capacity }, (_, index) => index < joined);
  const showDots = capacity <= 50;
  return (
    <div className={cn("flex flex-col gap-2", className)}>
      {showDots ? (
        <ol className="flex flex-wrap items-center gap-[5px]" aria-hidden>
          {seats.map((filled, index) => (
            <li key={index} className="flex items-center gap-[5px]">
              <span className={cn("block rounded-full transition-colors duration-150", compact ? "size-2.5" : "size-3", filled ? "bg-ink" : "border border-line-strong bg-surface")} />
              {index + 1 === target && target < capacity ? <span className="block h-4 w-[2px] rounded-full bg-orange-ink" title="Goal" /> : null}
            </li>
          ))}
        </ol>
      ) : (
        <div className="h-2 overflow-hidden rounded-full bg-kraft" aria-hidden>
          <div className="h-full rounded-full bg-ink" style={{ width: `${Math.min(100, (joined / capacity) * 100)}%` }} />
        </div>
      )}
      <p className={cn("tabular font-semibold text-ink-2", compact ? "text-[0.8125rem]" : "text-sm")}>
        <span className="text-ink">{joined} joined</span>
        <span aria-hidden> · </span>
        <span className="text-orange-ink">goal {target}</span>
        <span aria-hidden> · </span>
        {left === 0 ? "full" : `${left} ${left === 1 ? "place" : "places"} left`}
      </p>
    </div>
  );
}
