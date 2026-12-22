import { Check } from "lucide-react";
import { useEffect } from "react";
import { cn } from "@/utils/cn";

// Remembers the last verified count seen per find, so a stamp only animates when the SERVER's count
// genuinely went up while the student was watching (never on first paint, never guessed locally).
const lastSeenCounts = new Map<string, number>();

interface PunchCardProps {
  findId: string;
  verified: number;
  required: number;
  published: boolean;
  size?: "sm" | "md";
  className?: string;
}

// The Repeat-3 punch card: one stamped hole per verified delivered order, all values from the backend.
export function PunchCard({ findId, verified, required, published, size = "md", className }: PunchCardProps) {
  const previous = lastSeenCounts.get(findId);
  const animateFrom = previous !== undefined && verified > previous ? previous : verified;
  useEffect(() => {
    lastSeenCounts.set(findId, verified);
  }, [findId, verified]);

  const holes = Array.from({ length: Math.max(required, 1) }, (_, index) => index < verified);
  const hole = size === "sm" ? "size-7" : "size-9";
  const label = published ? "Repeat-3 verified" : `${Math.min(verified, required)} of ${required} purchases verified`;
  return (
    <div className={cn("flex items-center gap-3", className)}>
      <ol className="flex items-center gap-1.5" aria-label={label}>
        {holes.map((stamped, index) => (
          <li key={index} className={cn("relative grid shrink-0 place-items-center rounded-full", hole, stamped ? "" : "border-2 border-dashed border-line-strong bg-kraft")}>
            {stamped ? (
              <span
                className={cn(
                  "grid size-full -rotate-[8deg] place-items-center rounded-full border-2",
                  published ? "border-green bg-green-tint text-green" : "border-orange-ink bg-orange-tint text-orange-ink",
                  index >= animateFrom && "stamp-land",
                )}
                style={index >= animateFrom ? { animationDelay: `${(index - animateFrom) * 90}ms` } : undefined}
              >
                <Check className={size === "sm" ? "size-3.5" : "size-4"} strokeWidth={3} aria-hidden />
              </span>
            ) : null}
            <span className="sr-only">{stamped ? `Purchase ${index + 1} verified` : `Purchase ${index + 1} not yet verified`}</span>
          </li>
        ))}
      </ol>
      <p className={cn("font-semibold leading-tight", size === "sm" ? "text-[0.8125rem]" : "text-sm", published ? "text-green" : "text-ink-2")} aria-hidden>
        {label}
      </p>
    </div>
  );
}
