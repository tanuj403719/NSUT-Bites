import { Link2, RefreshCw, TriangleAlert, WifiOff } from "lucide-react";
import { Link } from "react-router";
import { Button } from "@/components/ui/Button";
import type { ApiError } from "@/utils/errors";
import { cn } from "@/utils/cn";

// Shows a failed request in plain words with the action that can fix it. Never shows fallback data.
export function ErrorState({ error, onRetry, className, compact = false }: { error: ApiError; onRetry?: () => void; className?: string; compact?: boolean }) {
  const swiggy = error.kind === "swiggy-not-connected" || error.kind === "swiggy-reconnect";
  const title =
    error.kind === "network" ? "You're offline from NSUT Bites"
    : error.kind === "swiggy-not-connected" ? "Connect Swiggy to continue"
    : error.kind === "swiggy-reconnect" ? "Reconnect your Swiggy account"
    : error.kind === "provider-timeout" || error.kind === "provider-unavailable" ? "Swiggy didn't answer"
    : error.kind === "not-found" ? "Not found"
    : "That didn't work";
  const Icon = error.kind === "network" ? WifiOff : swiggy ? Link2 : TriangleAlert;
  return (
    <div role="alert" className={cn("flex flex-col items-start gap-3 rounded-[var(--radius-card)] border border-red/30 bg-red-tint px-5 py-4", swiggy && "border-amber/30 bg-amber-tint", compact && "py-3", className)}>
      <div className="flex items-start gap-3">
        <Icon className={cn("mt-0.5 size-5 shrink-0", swiggy ? "text-amber" : "text-red")} aria-hidden />
        <div>
          <p className="font-semibold">{title}</p>
          <p className="text-[0.9375rem] text-ink-2">{error.message}</p>
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        {swiggy ? (
          <Button asChild size="sm">
            <Link to="/swiggy">{error.kind === "swiggy-reconnect" ? "Reconnect Swiggy" : "Connect Swiggy"}</Link>
          </Button>
        ) : null}
        {onRetry && error.kind !== "not-found" ? (
          <Button size="sm" variant="secondary" onClick={onRetry}>
            <RefreshCw className="size-4" aria-hidden /> Try again
          </Button>
        ) : null}
      </div>
    </div>
  );
}
