import { CalendarClock, Clock, Info, MapPin, ShoppingBag, UtensilsCrossed } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { toast } from "sonner";
import { Countdown } from "@/components/campus-drops/Countdown";
import { MenuDishCard } from "@/components/campus-drops/MenuDishCard";
import { SeatStrip } from "@/components/campus-drops/SeatStrip";
import { SplitStrip } from "@/components/campus-drops/SplitStrip";
import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/Button";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { Skeleton } from "@/components/ui/Skeleton";
import { BasketStatusPill, DropStatusPill } from "@/components/ui/StatusPill";
import { Tag } from "@/components/ui/Tag";
import { useBasketEditor } from "@/hooks/useBasketEditor";
import { useBasket, useDrop, useDropMenu, useJoinDrop } from "@/hooks/useCampusDrops";
import type { BasketResponse, CampusDropResponse } from "@/types/api";
import { formatPaise } from "@/utils/money";
import { formatDayTime, formatWindow } from "@/utils/time";
import { toApiError } from "@/utils/errors";
import { cn } from "@/utils/cn";

// The basket summary shown beside the menu (desktop) and as a sticky bar above the tab bar (phones).
function BasketBar({ dropId, basket, saving, className }: { dropId: string; basket: BasketResponse | undefined; saving: boolean; className?: string }) {
  if (!basket) return null;
  return (
    <div className={cn("flex items-center justify-between gap-3 rounded-[var(--radius-card)] bg-ink px-4 py-3 text-ground shadow-[var(--shadow-pop)]", className)}>
      <div className="min-w-0" aria-live="polite">
        <p className="tabular font-semibold">
          {basket.item_count} {basket.item_count === 1 ? "item" : "items"} · {formatPaise(basket.food_subtotal_paise)}
        </p>
        <p className="text-[0.8125rem] text-ground/75">{saving ? "Saving…" : basket.status === "finalized" ? "Finalized simulation estimate" : basket.status === "confirmed" ? "Confirmed for the simulation" : basket.status === "draft" ? "Draft — confirm in your basket" : "Add dishes to start"}</p>
      </div>
      <Button asChild size="sm" className="shrink-0">
        <Link to={`/drops/${dropId}/basket`}><ShoppingBag className="size-4" aria-hidden /> View basket</Link>
      </Button>
    </div>
  );
}

// The facts of one drop: where, when, how many, and the backend's own status message.
function DropFacts({ drop, onCutoff }: { drop: CampusDropResponse; onCutoff: () => void }) {
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <DropStatusPill status={drop.status} bookingOpen={drop.booking_open} />
        {drop.is_joined_by_me ? <Tag tone="green">You're in</Tag> : null}
        <Countdown cutoffIso={drop.booking_cutoff} bookingOpen={drop.booking_open} onReachZero={onCutoff} className="ml-1" />
      </div>
      <dl className="grid gap-3 text-[0.9375rem] sm:grid-cols-2">
        <div className="flex gap-2.5"><dt><MapPin className="mt-0.5 size-5 text-orange-ink" aria-label="Pickup point" /></dt><dd><span className="font-semibold">{drop.pickup_point.name}</span><span className="block text-[0.8125rem] text-ink-3">Proposed prototype location</span></dd></div>
        <div className="flex gap-2.5"><dt><Clock className="mt-0.5 size-5 text-orange-ink" aria-label="Pickup window" /></dt><dd><span className="tabular font-semibold">{formatWindow(drop.pickup_start, drop.pickup_end)}</span><span className="block text-[0.8125rem] text-ink-3">Pickup window, India time</span></dd></div>
        <div className="flex gap-2.5"><dt><CalendarClock className="mt-0.5 size-5 text-orange-ink" aria-label="Booking cutoff" /></dt><dd><span className="tabular font-semibold">{formatDayTime(drop.booking_cutoff)}</span><span className="block text-[0.8125rem] text-ink-3">Booking cutoff</span></dd></div>
      </dl>
      <SeatStrip joined={drop.participant_count} target={drop.target_participants} capacity={drop.capacity} />
      <p className="text-sm text-ink-2">{drop.status_message}</p>
      {drop.cancellation_reason ? <p className="rounded-[var(--radius-control)] bg-red-tint px-3 py-2 text-sm text-red"><span className="font-semibold">Reason: </span>{drop.cancellation_reason}</p> : null}
      <p className="text-[0.8125rem] text-ink-3">The goal of {drop.target_participants} is for efficiency, not a minimum: the drop goes ahead with everyone who joins, even if only one student does.</p>
    </div>
  );
}

// One Campus Drop: join or leave, then (once joined) build a basket from its simulated menu.
export function DropDetailPage() {
  const { dropId = "" } = useParams();
  const dropQuery = useDrop(dropId);
  const drop = dropQuery.data;
  const joined = drop?.is_joined_by_me ?? false;
  const menu = useDropMenu(dropId, joined);
  const basketQuery = useBasket(dropId, joined);
  const editor = useBasketEditor(dropId, basketQuery.data);
  const joinMutation = useJoinDrop(dropId);
  const [confirmLeave, setConfirmLeave] = useState(false);

  // Joins or leaves, showing the backend's own message.
  function setJoined(join: boolean) {
    joinMutation.mutate(join, {
      onSuccess: (result) => { toast.success(result.message); setConfirmLeave(false); },
      onError: (error) => { toast.error(toApiError(error).message); void dropQuery.refetch(); },
    });
  }

  if (dropQuery.isPending) {
    return <div className="space-y-4"><Skeleton className="h-9 w-2/3" /><Skeleton className="h-64 w-full rounded-[var(--radius-card)]" /></div>;
  }
  if (dropQuery.isError || !drop) return <ErrorState error={toApiError(dropQuery.error)} onRetry={() => void dropQuery.refetch()} />;

  const basket = basketQuery.data;
  const editable = Boolean(basket?.can_edit) && drop.booking_open;
  const hasBasketItems = (basket?.item_count ?? 0) > 0;

  return (
    <>
      <PageHeader backTo="/drops" backLabel="Campus Drops" title={drop.restaurant_name} description={drop.title} />

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <section aria-label="Drop details" className="rounded-[var(--radius-card)] bg-surface p-5 shadow-[var(--shadow-card)] sm:p-6">
          <DropFacts drop={drop} onCutoff={() => void dropQuery.refetch()} />
        </section>

        <aside className="flex flex-col gap-4">
          <div className="rounded-[var(--radius-card)] bg-kraft p-5">
            {joined ? (
              <>
                <p className="font-display text-xl font-bold">You've joined</p>
                <p className="mt-1 text-sm text-ink-2">Choose your food below. Joining is ordering intent — not an order.</p>
                {drop.booking_open ? (
                  <Button variant="secondary" className="mt-4 w-full" loading={joinMutation.isPending} loadingText="Leaving…" onClick={() => (hasBasketItems ? setConfirmLeave(true) : setJoined(false))}>Leave this drop</Button>
                ) : null}
              </>
            ) : drop.can_join ? (
              <>
                <p className="font-display text-xl font-bold">Join this slot</p>
                <p className="mt-1 text-sm text-ink-2">Then pick your own dishes from the menu. Even one student is enough for the drop to go ahead.</p>
                <Button size="lg" className="mt-4 w-full" loading={joinMutation.isPending} loadingText="Joining…" onClick={() => setJoined(true)}>Join Campus Drop</Button>
              </>
            ) : (
              <>
                <p className="font-display text-xl font-bold">{drop.remaining_capacity === 0 && drop.booking_open ? "This drop is full" : "Joining is closed"}</p>
                <p className="mt-1 text-sm text-ink-2">{drop.status_message}</p>
              </>
            )}
          </div>
          <div className="flex gap-2.5 rounded-[var(--radius-card)] border border-line-strong p-4 text-[0.8125rem] text-ink-2">
            <Info className="mt-0.5 size-4 shrink-0 text-ink" aria-hidden />
            <p>{drop.simulation_notice ?? "Simulated delivery: no Swiggy order, payment or delivery partner is arranged."}</p>
          </div>
        </aside>
      </div>

      {joined ? (
        <section aria-labelledby="menu-heading" className="mt-10">
          <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
            <div>
              <h2 id="menu-heading" className="text-[1.375rem] font-bold">Choose your food</h2>
              <p className="text-sm text-ink-2">Simulated prices set by the campus operator — not verified Swiggy prices.</p>
            </div>
            {basket ? <BasketStatusPill status={basket.status} /> : null}
          </div>
          {!editable && basket ? <p className="mb-4 rounded-[var(--radius-control)] bg-amber-tint px-4 py-3 text-sm text-amber">{basket.message}</p> : null}
          <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
            <div>
              {menu.isPending ? (
                <div className="grid gap-4 sm:grid-cols-2">{Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-72 rounded-[var(--radius-card)]" />)}</div>
              ) : menu.isError ? (
                <ErrorState error={toApiError(menu.error)} onRetry={() => void menu.refetch()} />
              ) : menu.data.items.length === 0 ? (
                <EmptyState icon={<UtensilsCrossed className="size-6" />} title="No dishes yet">The campus operator hasn't added this drop's menu yet. Check back before the cutoff.</EmptyState>
              ) : (
                <ul className="grid gap-4 sm:grid-cols-2">
                  {menu.data.items.map((item) => (
                    <li key={item.id}>
                      <MenuDishCard item={item} quantity={editor.quantities[item.id] ?? 0} onChange={(quantity) => editor.setQuantity(item.id, quantity)} editable={editable} />
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <div className="flex flex-col gap-4 lg:sticky lg:top-24 lg:self-start">
              <BasketBar dropId={dropId} basket={basket} saving={editor.saving} className="hidden lg:flex" />
              <section className="rounded-[var(--radius-card)] bg-surface p-5 shadow-[var(--shadow-card)]" aria-label="Delivery estimate">
                <SplitStrip />
                <div className="tear-x my-4" aria-hidden />
                <dl className="grid gap-1.5 text-sm">
                  <div className="flex justify-between gap-3"><dt className="text-ink-2">This drop's group delivery estimate</dt><dd className="tabular font-semibold">{formatPaise(drop.estimated_delivery_fee_paise)}</dd></div>
                  <div className="flex justify-between gap-3"><dt className="text-ink-2">Confirmed baskets now</dt><dd className="tabular font-semibold">{basket?.confirmed_participant_count ?? "—"}</dd></div>
                  <div className="flex justify-between gap-3"><dt className="text-ink-2">Your estimated share</dt><dd className="tabular text-right font-semibold">{basket?.estimated_delivery_share_paise !== null && basket?.estimated_delivery_share_paise !== undefined ? <>{formatPaise(basket.estimated_delivery_share_paise)} <span className="font-normal text-ink-3">({basket.estimate_status === "finalized" ? "finalized" : "provisional"})</span></> : "Confirm to see"}</dd></div>
                </dl>
              </section>
            </div>
          </div>
          <div className="fixed inset-x-0 bottom-[calc(4rem+env(safe-area-inset-bottom))] z-30 px-3 pb-2 lg:hidden">
            <BasketBar dropId={dropId} basket={basket} saving={editor.saving} className="mx-auto max-w-lg" />
          </div>
          <div className="h-20 lg:hidden" aria-hidden />
        </section>
      ) : drop.can_join ? (
        <EmptyState className="mt-10" icon={<UtensilsCrossed className="size-6" />} title="Join to see the menu">
          After joining you can choose dishes from this drop's simulated menu and see your share of the delivery estimate.
        </EmptyState>
      ) : null}

      <ConfirmDialog
        open={confirmLeave}
        onOpenChange={setConfirmLeave}
        title="Leave this Campus Drop?"
        description="Your place is freed for another student. Your basket goes back to draft and is no longer counted in the delivery split."
        confirmLabel="Leave drop"
        destructive
        loading={joinMutation.isPending}
        onConfirm={() => setJoined(false)}
      />
    </>
  );
}
