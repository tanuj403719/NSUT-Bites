import type { ButtonHTMLAttributes } from "react";
import { cn } from "@/utils/cn";

interface FilterChipProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  selected: boolean;
}

// A toggle chip for filters. Announces its state with aria-pressed; the hit area is at least 44px tall.
export function FilterChip({ selected, className, children, ...props }: FilterChipProps) {
  return (
    <button
      type="button"
      aria-pressed={selected}
      className={cn(
        "pressable relative inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-full border px-3.5 text-sm font-semibold",
        "before:absolute before:-inset-y-1 before:inset-x-0 before:content-['']",
        selected ? "border-ink bg-ink text-ground" : "border-line-strong bg-surface text-ink [@media(hover:hover)]:hover:bg-kraft",
        className,
      )}
      {...props}
    >
      {children}
    </button>
  );
}
