import { cn } from "@/utils/cn";

// The Indian veg / non-veg food mark (square with a dot), with a text label for screen readers.
// Shown only when the API says whether the dish is vegetarian.
export function VegMark({ isVeg, className, showText = false }: { isVeg: boolean | null | undefined; className?: string; showText?: boolean }) {
  if (isVeg === null || isVeg === undefined) return null;
  const colour = isVeg ? "var(--color-green)" : "var(--color-nonveg)";
  const label = isVeg ? "Vegetarian" : "Non-vegetarian";
  return (
    <span className={cn("inline-flex items-center gap-1.5 text-[0.8125rem] font-medium text-ink-2", className)}>
      <svg viewBox="0 0 16 16" className="size-4 shrink-0" role="img" aria-label={label}>
        <rect x="1" y="1" width="14" height="14" rx="2" fill="none" stroke={colour} strokeWidth="1.6" />
        {isVeg ? <circle cx="8" cy="8" r="3.6" fill={colour} /> : <path d="M8 4.2 11.8 11H4.2Z" fill={colour} />}
      </svg>
      {showText ? <span>{isVeg ? "Veg" : "Non-veg"}</span> : null}
    </span>
  );
}
