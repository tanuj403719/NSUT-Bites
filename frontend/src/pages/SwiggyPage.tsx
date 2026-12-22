import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CircleCheck, ExternalLink, Hourglass, Link2, ShieldCheck, Unlink } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { ErrorState } from "@/components/feedback/ErrorState";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/Button";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { Skeleton } from "@/components/ui/Skeleton";
import { Spinner } from "@/components/ui/Spinner";
import { Tag } from "@/components/ui/Tag";
import { queryKeys } from "@/config/queryKeys";
import { useSwiggyCooldown } from "@/hooks/useSwiggyCooldown";
import { useSwiggyStatus } from "@/hooks/useSwiggyStatus";
import { disconnectSwiggy, startSwiggyConnection } from "@/services/swiggyService";
import { toApiError } from "@/utils/errors";
import { clearSwiggyDataCaches } from "@/utils/swiggyCache";
import { formatCountdown } from "@/utils/time";

const MAX_WAIT_SECONDS = 300;

// Connects the student's own Swiggy account through Swiggy's official login page (OAuth).
// NSUT Bites never sees a Swiggy password, OTP or token: it only learns "connected" or not.
export function SwiggyPage() {
  const queryClient = useQueryClient();
  const [attempt, setAttempt] = useState<{ url: string; startedAt: number; deadline: number } | null>(null);
  const [timedOut, setTimedOut] = useState(false);
  const [confirmDisconnect, setConfirmDisconnect] = useState(false);
  const notified = useRef(false);

  // Only status answers fetched AFTER this attempt started count (an old "expired" must not end it early).
  const statusQuery = useSwiggyStatus(false);
  const freshState = attempt && statusQuery.dataUpdatedAt > attempt.startedAt ? statusQuery.data?.status : undefined;
  const finished = freshState === "connected" || freshState === "failed" || freshState === "expired";
  const waiting = attempt !== null && !timedOut && !finished;
  const status = useSwiggyStatus(waiting);
  // Seconds left in the Swiggy rate-limit pause. The backend refuses reconnects meanwhile; the button says so.
  const cooldownLeft = useSwiggyCooldown();

  const connect = useMutation({
    mutationFn: startSwiggyConnection,
    onSuccess: (result) => {
      if (result.status === "connected") {
        void queryClient.invalidateQueries({ queryKey: queryKeys.swiggyStatus });
        return;
      }
      if (result.authorization_url) {
        window.open(result.authorization_url, "_blank", "noopener,noreferrer");
        const now = Date.now();
        notified.current = false;
        setTimedOut(false);
        setAttempt({ url: result.authorization_url, startedAt: now, deadline: now + Math.min(result.expires_in ?? MAX_WAIT_SECONDS, MAX_WAIT_SECONDS) * 1000 });
        void queryClient.invalidateQueries({ queryKey: queryKeys.swiggyStatus });
      }
    },
    onError: (error) => toast.error(toApiError(error).message),
  });

  const disconnect = useMutation({
    mutationFn: () => disconnectSwiggy(false),
    onSuccess: (result) => {
      toast.success(result.message);
      setConfirmDisconnect(false);
      setAttempt(null);
      clearSwiggyDataCaches(queryClient); // orders, menus and searches from this connection are gone too
      void queryClient.invalidateQueries({ queryKey: ["swiggy"] });
    },
    onError: (error) => toast.error(toApiError(error).message),
  });

  // Stops waiting when the login window's time runs out (polling stops with it).
  useEffect(() => {
    if (!attempt) return;
    const timer = window.setTimeout(() => setTimedOut(true), Math.max(0, attempt.deadline - Date.now()));
    return () => window.clearTimeout(timer);
  }, [attempt]);

  // Tells the student once when this attempt connected, and drops anything cached from an earlier connection
  // (orders, menus, searches), so everything is fetched again with the new connection.
  useEffect(() => {
    if (freshState === "connected" && !notified.current) {
      notified.current = true;
      toast.success("Swiggy connected.");
      clearSwiggyDataCaches(queryClient);
    }
  }, [freshState, queryClient]);

  const authUrl = attempt?.url ?? null;
  const state = status.data?.status;
  return (
    <div className="max-w-2xl">
      <PageHeader title="Swiggy connection" description="Connect your own Swiggy account so NSUT Bites can read your past orders and verify your Campus Finds." />
      {status.isPending ? (
        <Skeleton className="h-48 w-full rounded-[var(--radius-card)]" />
      ) : status.isError ? (
        <ErrorState error={toApiError(status.error)} onRetry={() => void status.refetch()} />
      ) : (
        <section className="rounded-[var(--radius-card)] bg-surface p-5 shadow-[var(--shadow-card)] sm:p-6" aria-live="polite">
          {cooldownLeft > 0 ? (
            <p role="status" className="mb-4 flex items-start gap-2.5 rounded-[var(--radius-control)] bg-amber-tint px-4 py-3 text-sm text-amber">
              <Hourglass className="mt-0.5 size-4 shrink-0" aria-hidden />
              <span>
                <span className="font-semibold">Swiggy is limiting requests.</span> NSUT Bites has paused Swiggy calls and reconnecting for{" "}
                <span className="font-semibold tabular-nums">{formatCountdown(cooldownLeft)}</span>. Swiggy doesn't say exactly when its limit resets.
              </span>
            </p>
          ) : null}
          {state === "connected" ? (
            <div className="flex flex-col gap-4">
              <div className="flex items-center gap-3">
                <CircleCheck className="size-8 text-green" aria-hidden />
                <div>
                  <p className="font-display text-xl font-bold">Connected</p>
                  <p className="text-sm text-ink-2">{status.data.message}</p>
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                <Button variant="danger" onClick={() => setConfirmDisconnect(true)}><Unlink className="size-4" aria-hidden /> Disconnect</Button>
              </div>
            </div>
          ) : waiting ? (
            <div className="flex flex-col gap-4">
              <div className="flex items-center gap-3">
                <Spinner className="size-6 text-orange-ink" />
                <div>
                  <p className="font-display text-xl font-bold">Waiting for Swiggy…</p>
                  <p className="text-sm text-ink-2">Finish logging in on Swiggy's page in the other tab. This page updates by itself.</p>
                </div>
              </div>
              {authUrl ? (
                <Button asChild variant="secondary" className="w-fit">
                  <a href={authUrl} target="_blank" rel="noopener noreferrer">Open Swiggy login again <ExternalLink className="size-4" aria-hidden /></a>
                </Button>
              ) : null}
            </div>
          ) : (
            <div className="flex flex-col gap-4">
              <div className="flex flex-wrap items-center gap-3">
                <Link2 className="size-8 text-orange-ink" aria-hidden />
                <div className="min-w-0">
                  <p className="font-display text-xl font-bold">{state === "expired" ? "Reconnection needed" : state === "failed" ? "The last attempt didn't finish" : "Not connected"}</p>
                  <p className="text-sm text-ink-2">{status.data?.message}</p>
                </div>
                {state === "expired" ? <Tag tone="amber">Expired</Tag> : null}
              </div>
              <Button size="lg" className="w-full sm:w-fit" loading={connect.isPending} loadingText="Opening Swiggy…" disabled={cooldownLeft > 0} onClick={() => connect.mutate()}>
                {cooldownLeft > 0
                  ? <>Wait {formatCountdown(cooldownLeft)}</>
                  : <>{state === "expired" || state === "failed" ? "Reconnect Swiggy" : "Connect Swiggy"} <ExternalLink className="size-4" aria-hidden /></>}
              </Button>
            </div>
          )}
        </section>
      )}
      <ul className="mt-6 space-y-3 text-[0.9375rem] text-ink-2">
        <li className="flex gap-3"><ShieldCheck className="mt-0.5 size-5 shrink-0 text-green" aria-hidden /> You log in on Swiggy's own page. NSUT Bites never asks for your Swiggy password, OTP or phone number.</li>
        <li className="flex gap-3"><ShieldCheck className="mt-0.5 size-5 shrink-0 text-green" aria-hidden /> NSUT Bites only reads restaurants, menus and your past orders. It can't place orders, change your cart or take payments.</li>
      </ul>
      <ConfirmDialog
        open={confirmDisconnect}
        onOpenChange={setConfirmDisconnect}
        title="Disconnect Swiggy?"
        description="NSUT Bites will stop reading your orders. Pending Campus Finds can't be verified until you connect again."
        confirmLabel="Disconnect"
        destructive
        loading={disconnect.isPending}
        onConfirm={() => disconnect.mutate()}
      />
    </div>
  );
}
