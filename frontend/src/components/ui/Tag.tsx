import type { ReactNode } from "react";
import { cn } from "@/utils/cn";

export type TagTone = "neutral" | "green" | "amber" | "orange" | "red" | "ink";

const toneClass: Record<TagTone, string> = {
  neutral: "bg-kraft text-ink-2",
  green: "bg-green-tint text-green",
  amber: "bg-amber-tint text-amber",
  orange: "bg-orange-tint text-orange-ink",
  red: "bg-red-tint text-red",
  ink: "border border-line-strong bg-surface text-ink-2",
};

// A compact label for status or data source ("Live from Swiggy", "Mock data", "Simulated price"…).
export function Tag({ tone = "neutral", icon, children, className }: { tone?: TagTone; icon?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <span className={cn("inline-flex h-6 shrink-0 items-center gap-1 rounded-full px-2.5 text-xs font-semibold leading-none", toneClass[tone], className)}>
      {icon}
      {children}
    </span>
  );
}
