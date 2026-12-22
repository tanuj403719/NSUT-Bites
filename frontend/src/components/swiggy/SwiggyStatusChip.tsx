import { Link } from "react-router";
import { useSwiggyStatus } from "@/hooks/useSwiggyStatus";
import { cn } from "@/utils/cn";

// A small link showing whether Swiggy is connected (green dot) or not (amber dot); opens the Swiggy page.
export function SwiggyStatusChip({ className }: { className?: string }) {
  const { data, isPending, isError } = useSwiggyStatus();
  const connected = data?.connected === true;
  const label = isPending ? "Swiggy…" : isError ? "Swiggy status unknown" : connected ? "Swiggy connected" : "Connect Swiggy";
  return (
    <Link
      to="/swiggy"
      className={cn("pressable inline-flex h-9 items-center gap-2 rounded-full border border-line-strong bg-surface px-3 text-sm font-semibold [@media(hover:hover)]:hover:bg-kraft", className)}
    >
      <span aria-hidden className={cn("size-2.5 rounded-full", isPending || isError ? "bg-line-strong" : connected ? "bg-green" : "bg-amber-ink")} />
      <span className="whitespace-nowrap">{label}</span>
    </Link>
  );
}
