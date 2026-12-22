import { Pencil, Receipt, RefreshCw, Stamp, Ticket, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { toast } from "sonner";
import { PunchCard } from "@/components/campus-finds/PunchCard";
import { DropTicket } from "@/components/campus-drops/DropTicket";
import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/Button";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { Dialog } from "@/components/ui/Dialog";
import { FieldShell, TextArea } from "@/components/ui/Field";
import { RatingInput, RatingStars } from "@/components/ui/Rating";
import { Skeleton } from "@/components/ui/Skeleton";
import { FindStatusPill } from "@/components/ui/StatusPill";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/Tabs";
import { useDeleteFind, useMyFinds, useUpdateFind, useVerifyFind } from "@/hooks/useCampusFinds";
import { useMyDrops } from "@/hooks/useCampusDrops";
import { LIMITS, type CampusFindOwnerResponse } from "@/types/api";
import { formatCountdown, formatRelative } from "@/utils/time";
import { toApiError } from "@/utils/errors";

// Cooldown end times per find, kept for the browser session after the backend answers 429 with Retry-After.
const cooldownUntil = new Map<string, number>();

// Seconds left until a find's stored cooldown ends (0 when there is none).
function secondsUntil(findId: string): number {
  return Math.max(0, Math.ceil(((cooldownUntil.get(findId) ?? 0) - Date.now()) / 1000));
}
// The "Check again" cooldown for one find. The value only changes inside the 1-second timer callback (and
// when a new cooldown starts), never by reading the clock during render.
function useCooldown(findId: string): [number, (seconds: number) => void] {
  const [left, setLeft] = useState(() => secondsUntil(findId));
  useEffect(() => {
    if (left <= 0) return;
    const timer = window.setInterval(() => setLeft(secondsUntil(findId)), 1000);
    return () => window.clearInterval(timer);
  }, [left, findId]);
  return [left, (seconds: number) => { cooldownUntil.set(findId, Date.now() + seconds * 1000); setLeft(seconds); }];
}

// One of the student's own finds, with Check again (pending), Edit and Delete.
function MyFindCard({ find }: { find: CampusFindOwnerResponse }) {
  const verify = useVerifyFind();
  const update = useUpdateFind();
  const remove = useDeleteFind();
  const [cooldownLeft, startCooldown] = useCooldown(find.id);
  const [editing, setEditing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [rating, setRating] = useState(find.rating);
  const [review, setReview] = useState(find.review);
  const pending = find.status === "pending";
  // Mock (demo) reviews can never be verified, so "Check again" would only fail.
  const canCheckAgain = pending && find.verification_reason !== "MOCK_DATA_NOT_VERIFIABLE";

  // Asks the backend to check the student's Swiggy orders again (it enforces its own cooldown).
  function checkAgain() {
    verify.mutate(find.id, {
      onSuccess: (result) => toast.message(result.message),
      onError: (error) => {
        const apiError = toApiError(error);
        // The review's own check cooldown, or a Swiggy rate-limit pause: either way "Check again" waits.
        if ((apiError.kind === "cooldown" || apiError.kind === "provider-rate-limited") && apiError.retryAfterSeconds) startCooldown(apiError.retryAfterSeconds);
        toast.error(apiError.message);
      },
    });
  }

  // Saves an edited rating/review.
  function saveEdit() {
    update.mutate(
      { findId: find.id, body: { rating, review: review.trim() } },
      { onSuccess: () => { toast.success("Review updated."); setEditing(false); }, onError: (error) => toast.error(toApiError(error).message) },
    );
  }

  return (
    <article className="flex flex-col rounded-[var(--radius-card)] bg-surface shadow-[var(--shadow-card)]">
      <div className="flex flex-col gap-2.5 p-5">
        <div className="flex flex-wrap items-center gap-2">
          <FindStatusPill status={find.status} />
          <span className="text-[0.8125rem] text-ink-3">Shared {formatRelative(find.created_at)}</span>
        </div>
        <div className="min-w-0">
          <h3 className="text-[1.25rem] font-semibold leading-tight"><Link to={`/finds/${find.id}`} className="[@media(hover:hover)]:hover:text-orange-ink">{find.dish_name}</Link></h3>
          <p className="truncate text-sm text-ink-2">{find.restaurant_name ?? "Restaurant"}</p>
        </div>
        <RatingStars rating={find.rating} />
        <p className="line-clamp-3 text-[0.9375rem]">“{find.review}”</p>
      </div>
      <div className="tear-x mx-5" aria-hidden />
      <div className="flex flex-col gap-3 p-5">
        <PunchCard findId={find.id} verified={find.verified_purchase_count} required={find.required_purchase_count} published={!pending} />
        {pending && find.verification_message ? <p className="text-sm text-ink-2">{find.verification_message}</p> : null}
        {pending && find.last_verification_at ? <p className="text-[0.8125rem] text-ink-3">Last checked {formatRelative(find.last_verification_at)}</p> : null}
        <div className="flex flex-wrap gap-2">
          {canCheckAgain ? (
            <Button size="sm" onClick={checkAgain} loading={verify.isPending} loadingText="Checking…" disabled={cooldownLeft > 0}>
              <RefreshCw className="size-4" aria-hidden />
              {cooldownLeft > 0 ? <span className="tabular">Check again in {formatCountdown(cooldownLeft)}</span> : "Check again"}
            </Button>
          ) : null}
          <Button size="sm" variant="secondary" onClick={() => { setRating(find.rating); setReview(find.review); setEditing(true); }}><Pencil className="size-4" aria-hidden /> Edit</Button>
          <Button size="sm" variant="ghost" className="text-red" onClick={() => setDeleting(true)}><Trash2 className="size-4" aria-hidden /> Delete</Button>
        </div>
      </div>

      <Dialog open={editing} onOpenChange={setEditing} title="Edit your review" description={find.dish_name}>
        <div className="flex flex-col gap-4">
          <RatingInput value={rating} onChange={setRating} name={`rating-${find.id}`} />
          <FieldShell label="Review" hint={`${review.trim().length}/${LIMITS.reviewMax}`}>
            {({ inputId, describedBy }) => <TextArea id={inputId} value={review} maxLength={LIMITS.reviewMax} onChange={(e) => setReview(e.target.value)} aria-describedby={describedBy} />}
          </FieldShell>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setEditing(false)}>Cancel</Button>
            <Button onClick={saveEdit} loading={update.isPending} loadingText="Saving…" disabled={!review.trim() || rating < 1}>Save changes</Button>
          </div>
        </div>
      </Dialog>
      <ConfirmDialog
        open={deleting}
        onOpenChange={setDeleting}
        title="Delete this review?"
        description={`Your review of ${find.dish_name} and its verification progress will be removed. This can't be undone.`}
        confirmLabel="Delete review"
        destructive
        loading={remove.isPending}
        onConfirm={() => remove.mutate(find.id, { onSuccess: () => { toast.success("Review deleted."); setDeleting(false); }, onError: (error) => toast.error(toApiError(error).message) })}
      />
    </article>
  );
}

// My Activity: the student's own reviews (pending and published) and the Campus Drops they joined.
export function ActivityPage() {
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "drops" ? "drops" : "reviews";
  const finds = useMyFinds();
  const myDrops = useMyDrops();
  const pending = finds.data?.items.filter((find) => find.status === "pending") ?? [];
  const published = finds.data?.items.filter((find) => find.status === "published") ?? [];

  return (
    <>
      <PageHeader
        title="My Activity"
        description="Your reviews and the Campus Drops you've joined."
        actions={<Button asChild variant="secondary"><Link to="/orders"><Receipt className="size-4" aria-hidden /> Previous orders</Link></Button>}
      />
      <Tabs value={tab} onValueChange={(value) => setParams(value === "drops" ? { tab: "drops" } : {}, { replace: true })}>
        <TabsList aria-label="Activity">
          <TabsTrigger value="reviews"><Stamp className="size-4" aria-hidden /> Reviews</TabsTrigger>
          <TabsTrigger value="drops"><Ticket className="size-4" aria-hidden /> Drops</TabsTrigger>
        </TabsList>
        <TabsContent value="reviews">
          {finds.isPending ? (
            <div className="grid gap-4 md:grid-cols-2">{Array.from({ length: 2 }, (_, i) => <Skeleton key={i} className="h-72 rounded-[var(--radius-card)]" />)}</div>
          ) : finds.isError ? (
            <ErrorState error={toApiError(finds.error)} onRetry={() => void finds.refetch()} />
          ) : finds.data.items.length === 0 ? (
            <EmptyState icon={<Stamp className="size-6" />} title="You haven't shared a find yet" action={<Button asChild><Link to="/finds/new">Share a find</Link></Button>}>
              Pick a dish from one of your delivered Swiggy orders. It goes public after three separate delivered orders of it are verified.
            </EmptyState>
          ) : (
            <div className="flex flex-col gap-8">
              <section aria-labelledby="pending-heading">
                <h2 id="pending-heading" className="mb-3 text-[1.375rem] font-bold">Pending verification <span className="tabular text-ink-3">({pending.length})</span></h2>
                {pending.length === 0 ? <p className="text-ink-2">Nothing waiting for verification.</p> : (
                  <ul className="grid gap-4 md:grid-cols-2">{pending.map((find) => <li key={find.id}><MyFindCard find={find} /></li>)}</ul>
                )}
              </section>
              <section aria-labelledby="published-heading">
                <h2 id="published-heading" className="mb-3 text-[1.375rem] font-bold">Published <span className="tabular text-ink-3">({published.length})</span></h2>
                {published.length === 0 ? <p className="text-ink-2">None published yet — each needs three verified purchases.</p> : (
                  <ul className="grid gap-4 md:grid-cols-2">{published.map((find) => <li key={find.id}><MyFindCard find={find} /></li>)}</ul>
                )}
              </section>
            </div>
          )}
        </TabsContent>
        <TabsContent value="drops">
          {myDrops.isPending ? (
            <div className="grid gap-5 lg:grid-cols-2"><Skeleton className="h-64 rounded-[var(--radius-card)]" /></div>
          ) : myDrops.isError ? (
            <ErrorState error={toApiError(myDrops.error)} onRetry={() => void myDrops.refetch()} />
          ) : myDrops.data.items.length === 0 ? (
            <EmptyState icon={<Ticket className="size-6" />} title="No joined drops" action={<Button asChild variant="secondary"><Link to="/drops">Browse Campus Drops</Link></Button>}>
              Join a Campus Drop to choose food for a campus pickup slot.
            </EmptyState>
          ) : (
            <ul className="grid gap-5 lg:grid-cols-2">{myDrops.data.items.map((drop) => <li key={drop.id}><DropTicket drop={drop} /></li>)}</ul>
          )}
        </TabsContent>
      </Tabs>
    </>
  );
}
