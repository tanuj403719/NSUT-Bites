import type { ReactNode } from "react";
import { cn } from "@/utils/cn";

// An empty result that tells the student what to do next (one action), instead of fabricating content.
export function EmptyState({ icon, title, children, action, className }: { icon?: ReactNode; title: string; children?: ReactNode; action?: ReactNode; className?: string }) {
  return (
    <div className={cn("flex flex-col items-start gap-3 rounded-[var(--radius-card)] border border-dashed border-line-strong bg-ground px-5 py-6 sm:px-6", className)}>
      {icon ? <div className="text-orange-ink" aria-hidden>{icon}</div> : null}
      <div className="max-w-prose">
        <h3 className="text-lg font-semibold">{title}</h3>
        {children ? <div className="mt-1 text-[0.9375rem] text-ink-2">{children}</div> : null}
      </div>
      {action}
    </div>
  );
}
