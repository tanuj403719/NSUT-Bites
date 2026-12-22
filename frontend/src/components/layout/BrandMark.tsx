import { cn } from "@/utils/cn";

// The NSUT Bites mark: a canteen token with a punched centre, plus the wordmark.
export function BrandMark({ className, withWordmark = true }: { className?: string; withWordmark?: boolean }) {
  return (
    <span className={cn("inline-flex items-center gap-2", className)}>
      <svg viewBox="0 0 32 32" className="size-8 shrink-0" aria-hidden>
        <rect width="32" height="32" rx="9" fill="var(--color-orange)" />
        <circle cx="16" cy="16" r="9" fill="none" stroke="var(--color-ink)" strokeWidth="3" />
        <circle cx="16" cy="16" r="3" fill="var(--color-ink)" />
      </svg>
      {withWordmark ? <span translate="no" className="font-display text-[1.375rem] font-bold leading-none tracking-tight">NSUT Bites</span> : null}
    </span>
  );
}
