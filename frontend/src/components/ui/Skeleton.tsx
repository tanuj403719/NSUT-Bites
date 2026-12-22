import { cn } from "@/utils/cn";

// A calm placeholder block shaped like the content that is loading (no pulse under reduced motion).
export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={cn("skeleton", className)} />;
}
