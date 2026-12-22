import { ThumbsUp } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { toast } from "sonner";
import { useHelpfulVote } from "@/hooks/useCampusFinds";
import { toApiError } from "@/utils/errors";
import { cn } from "@/utils/cn";

// "Helpful" toggle for a published find. Shows only the backend's count; hidden for the student's own find.
export function HelpfulButton({ findId, count, mine, active }: { findId: string; count: number; mine: boolean; active: boolean }) {
  const vote = useHelpfulVote();
  const reduceMotion = useReducedMotion();
  if (mine) {
    return <span className="tabular text-sm font-semibold text-ink-2">{count} found this helpful</span>;
  }
  // Sends the vote; while it is in flight the button is disabled, so a double click can't send twice.
  function toggle() {
    vote.mutate(
      { findId, helpful: !active },
      { onError: (error) => toast.error(toApiError(error).message) },
    );
  }
  return (
    <button
      type="button"
      onClick={toggle}
      disabled={vote.isPending}
      aria-pressed={active}
      className={cn(
        "pressable inline-flex h-10 cursor-pointer items-center gap-2 rounded-full border px-3.5 text-sm font-semibold disabled:cursor-progress",
        active ? "border-green bg-green-tint text-green" : "border-line-strong bg-surface text-ink [@media(hover:hover)]:hover:bg-kraft",
      )}
    >
      <motion.span key={String(active)} initial={reduceMotion || !active ? false : { scale: 1 }} animate={active && !reduceMotion ? { scale: [1, 1.18, 1] } : { scale: 1 }} transition={{ duration: 0.22, ease: [0.23, 1, 0.32, 1] }} className="inline-flex">
        <ThumbsUp className={cn("size-4", active && "fill-current")} aria-hidden />
      </motion.span>
      <span>Helpful</span>
      <span className="tabular min-w-[1.5ch] text-ink-2" aria-label={`${count} votes`}>{count}</span>
    </button>
  );
}
