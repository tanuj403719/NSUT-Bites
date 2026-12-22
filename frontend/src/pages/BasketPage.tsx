import { Info, Lock, ShoppingBag, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { toast } from "sonner";
import { QuantityStepper } from "@/components/campus-drops/QuantityStepper";
import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/Button";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { Skeleton } from "@/components/ui/Skeleton";
import { BasketStatusPill } from "@/components/ui/StatusPill";
import { Tag } from "@/components/ui/Tag";
import { useBasketEditor } from "@/hooks/useBasketEditor";
import { useBasket, useConfirmBasket, useDeleteBasket, useDrop } from "@/hooks/useCampusDrops";
import { LIMITS, type BasketResponse } from "@/types/api";
import { formatPaise } from "@/utils/money";
import { formatDayTime } from "@/utils/time";
import { toApiError } from "@/utils/errors";
import { cn } from "@/utils/cn";

// The estimate block: provisional (can still change) or finalized (frozen), always the backend's numbers.
function EstimateSummary({ basket }: { basket: BasketResponse }) {
  const finalized = basket.estimate_status === "finalized";
  const hasEstimate = basket.estimate_status !== "none";
  return (
    <section aria-label="Estimate" className={cn("rounded-[var(--radius-card)] p-5", finalized ? "bg-surface shadow-[var(--shadow-card)] ring-1 ring-ink" : "bg-surface shadow-[var(--shadow-card)]")}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-bold">{finalized ? "Finalized simulation estimate" : "Your estimate"}</h2>
        {finalized ? <Tag tone="ink" icon={<Lock className="size-3.5" aria-hidden />}>Frozen</Tag> : hasEstimate ? <Tag tone="amber">Provisional</Tag> : null}
      </div>
      <dl className="mt-4 grid gap-2 text-[0.9375rem]">
        <div className="flex justify-between gap-3"><dt className="text-ink-2">Food subtotal</dt><dd className="tabular font-semibold">{formatPaise(basket.food_subtotal_paise)}</dd></div>
        <div className="flex justify-between gap-3"><dt className="text-ink-2">Group delivery estimate</dt><dd className="tabular">{formatPaise(basket.group_delivery_fee_paise)}</dd></div>
        <div className="flex justify-between gap-3"><dt className="text-ink-2">Confirmed baskets</dt><dd className="tabular">{basket.confirmed_participant_count}</dd></div>
        <div className="flex justify-between gap-3"><dt className="text-ink-2">Your delivery share</dt><dd className="tabular font-semibold">{hasEstimate ? formatPaise(basket.estimated_delivery_share_paise) : "—"}</dd></div>
      </dl>
      <div className="tear-x my-4" aria-hidden />
      <div className="flex items-baseline justify-between gap-3">
        <span className="font-semibold">Estimated total</span>
        <span className="tabular font-display text-[1.75rem] font-bold leading-none">{hasEstimate ? formatPaise(basket.estimated_total_paise) : "—"}</span>
      </div>
      <p className="mt-3 text-[0.8125rem] text-ink-2">
        {finalized
          ? `Frozen when the drop was finalized${basket.finalized_at ? ` (${formatDayTime(basket.finalized_at)})` : ""}. It is a simulation estimate — not an order and nothing is paid.`
          : hasEstimate
            ? "Provisional: your share changes as other students confirm, edit or leave, until an operator finalizes the drop."
            : "Confirm your basket to be counted in the delivery split and see your share."}
      </p>
      {basket.charges_note ? <p className="mt-2 text-[0.8125rem] text-ink-3">{basket.charges_note}</p> : null}
    </section>
  );
}

// The student's own simulated basket for one drop: lines, server totals, confirm, and remove.
export function BasketPage() {
  const { dropId = "" } = useParams();
  const dropQuery = useDrop(dropId);
  const basketQuery = useBasket(dropId);
  const basket = basketQuery.data;
  const editor = useBasketEditor(dropId, basket);
  const confirm = useConfirmBasket(dropId);
  const remove = useDeleteBasket(dropId);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [agreed, setAgreed] = useState(false);
  const [removeOpen, setRemoveOpen] = useState(false);

  // Sends the explicit simulation agreement.
  function confirmBasket() {
    confirm.mutate(undefined, {
      onSuccess: (result) => { toast.success(result.message); setConfirmOpen(false); setAgreed(false); },
      onError: (error) => toast.error(toApiError(error).message),
    });
  }

  // Removes the whole basket.
  function removeBasket() {
    remove.mutate(undefined, {
      onSuccess: (result) => { toast.success(result.message); setRemoveOpen(false); },
      onError: (error) => toast.error(toApiError(error).message),
    });
  }

  if (basketQuery.isPending || dropQuery.isPending) {
    return <div className="space-y-4"><Skeleton className="h-9 w-1/2" /><Skeleton className="h-64 w-full rounded-[var(--radius-card)]" /></div>;
  }
  if (basketQuery.isError) return <ErrorState error={toApiError(basketQuery.error)} onRetry={() => void basketQuery.refetch()} />;
  if (!basket) return null;

  const drop = dropQuery.data;
  const editable = basket.can_edit;
  const lines = basket.items;
  return (
    <>
      <PageHeader
        backTo={`/drops/${dropId}`}
        backLabel={drop?.restaurant_name ?? "Campus Drop"}
        title="Your basket"
        description={drop ? `${drop.restaurant_name} · pickup at ${drop.pickup_point.name}` : undefined}
        actions={<BasketStatusPill status={basket.status} />}
      />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="flex flex-col gap-4">
          <p className="rounded-[var(--radius-control)] bg-kraft px-4 py-3 text-sm text-ink-2" aria-live="polite">{basket.message}</p>
          {lines.length === 0 ? (
            <EmptyState icon={<ShoppingBag className="size-6" />} title="Your basket is empty" action={editable ? <Button asChild variant="secondary"><Link to={`/drops/${dropId}`}>Choose dishes</Link></Button> : undefined}>
              {basket.is_joined ? "Add dishes from this drop's simulated menu." : "Join the drop first to create a basket."}
            </EmptyState>
          ) : (
            <section aria-label="Basket items" className="rounded-[var(--radius-card)] bg-surface shadow-[var(--shadow-card)]">
              <ul className="divide-y divide-line">
                {lines.map((line) => (
                  <li key={line.menu_item_id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-4">
                    <div className="min-w-0 flex-1">
                      <p className="font-semibold">{line.item_name}</p>
                      <p className="tabular text-sm text-ink-2">{formatPaise(line.unit_price_paise)} each</p>
                    </div>
                    {editable ? (
                      <QuantityStepper value={editor.quantities[line.menu_item_id] ?? line.quantity} max={LIMITS.basketQuantityMax} onChange={(quantity) => editor.setQuantity(line.menu_item_id, quantity)} label={line.item_name} />
                    ) : (
                      <span className="tabular text-sm font-semibold text-ink-2">×{line.quantity}</span>
                    )}
                    <span className="tabular w-20 text-right font-semibold">{formatPaise(line.line_total_paise)}</span>
                  </li>
                ))}
              </ul>
              {editable ? (
                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line px-5 py-3">
                  <Button asChild variant="link" size="sm"><Link to={`/drops/${dropId}`}>Add more dishes</Link></Button>
                  <span className="text-[0.8125rem] text-ink-3" aria-live="polite">{editor.saving ? "Saving…" : "Line totals come from NSUT Bites' menu prices."}</span>
                </div>
              ) : null}
            </section>
          )}
          {basket.simulation_notice ? (
            <p className="flex gap-2.5 text-[0.8125rem] text-ink-2"><Info className="mt-0.5 size-4 shrink-0" aria-hidden />{basket.simulation_notice}</p>
          ) : null}
        </div>

        <aside className="flex flex-col gap-4 lg:sticky lg:top-24 lg:self-start">
          <EstimateSummary basket={basket} />
          {editable && lines.length > 0 ? (
            <div className="flex flex-col gap-2">
              {basket.status !== "confirmed" ? (
                <Button size="lg" onClick={() => setConfirmOpen(true)} disabled={editor.saving}>Confirm simulated basket</Button>
              ) : (
                <p className="text-sm font-semibold text-green">Confirmed — you're counted in the delivery split.</p>
              )}
              <Button variant="ghost" className="text-red" onClick={() => setRemoveOpen(true)}><Trash2 className="size-4" aria-hidden /> Remove basket</Button>
            </div>
          ) : null}
        </aside>
      </div>

      <ConfirmDialog
        open={confirmOpen}
        onOpenChange={(open) => { setConfirmOpen(open); if (!open) setAgreed(false); }}
        title="Confirm simulated basket"
        description="This is a simulation. Confirming counts your basket in this drop's delivery split. No Swiggy order is placed and no payment is taken."
        confirmLabel="Confirm basket"
        confirmDisabled={!agreed}
        loading={confirm.isPending}
        onConfirm={confirmBasket}
      >
        <label className="flex cursor-pointer items-start gap-3 rounded-[var(--radius-control)] border border-line-strong p-3">
          <input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} className="mt-0.5 size-5 shrink-0 accent-[var(--color-orange-ink)]" />
          <span className="text-[0.9375rem]">I understand this is a simulated estimate and agree to take part in the simulation.</span>
        </label>
      </ConfirmDialog>
      <ConfirmDialog
        open={removeOpen}
        onOpenChange={setRemoveOpen}
        title="Remove your basket?"
        description="All dishes are removed and you're no longer counted in the delivery split. You stay joined to the drop."
        confirmLabel="Remove basket"
        destructive
        loading={remove.isPending}
        onConfirm={removeBasket}
      />
    </>
  );
}
