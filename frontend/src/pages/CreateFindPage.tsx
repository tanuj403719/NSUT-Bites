import { ArrowLeft, ArrowRight, Info, Receipt } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { PunchCard } from "@/components/campus-finds/PunchCard";
import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { PageHeader } from "@/components/layout/PageHeader";
import { OrderListItem } from "@/components/swiggy/OrderListItem";
import { looksDelivered } from "@/utils/orders";
import { SourceTag } from "@/components/swiggy/SourceTag";
import { Button } from "@/components/ui/Button";
import { FieldShell, TextArea } from "@/components/ui/Field";
import { RatingInput } from "@/components/ui/Rating";
import { Skeleton } from "@/components/ui/Skeleton";
import { FindStatusPill } from "@/components/ui/StatusPill";
import { VegMark } from "@/components/ui/VegMark";
import { useCreateFind } from "@/hooks/useCampusFinds";
import { useOrderDetails, useOrders } from "@/hooks/useOrders";
import { LIMITS, type CampusFindActionResponse, type PurchasedItem } from "@/types/api";
import { toApiError } from "@/utils/errors";
import { cn } from "@/utils/cn";

const STEPS = ["Order", "Dish", "Rating", "Review", "Share"] as const;

// A stable key for a purchased item (item_id when Swiggy gives one, otherwise its position).
function itemKey(item: PurchasedItem, index: number): string {
  return item.item_id ?? `index-${index}`;
}

// The guided "share a Campus Find" journey: order → dish → rating → review → consent → result.
export function CreateFindPage() {
  const [params] = useSearchParams();
  const [step, setStep] = useState(params.get("order") ? 1 : 0);
  const [orderRef, setOrderRef] = useState<string | null>(params.get("order"));
  const [dishKey, setDishKey] = useState<string | null>(null);
  const [rating, setRating] = useState(0);
  const [review, setReview] = useState("");
  const [consent, setConsent] = useState(false);
  const [result, setResult] = useState<CampusFindActionResponse | null>(null);
  const orders = useOrders();
  const details = useOrderDetails(orderRef);
  const create = useCreateFind();

  const items = details.data?.items ?? [];
  const chosenIndex = items.findIndex((item, index) => itemKey(item, index) === dishKey);
  const chosenItem = chosenIndex >= 0 ? items[chosenIndex] : null;
  const eligible = details.data?.status_eligible_for_verified_review ?? false;
  const reviewTrimmed = review.trim();

  // Asks the browser to warn before closing or reloading the tab while a typed review is not yet shared.
  const unsaved = reviewTrimmed.length > 0 && !result;
  useEffect(() => {
    if (!unsaved) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [unsaved]);

  // Sends only what the backend asks for: the order reference, the dish as returned by the order, the
  // rating, the review and the explicit consent. Prices, counts and verification are decided by the backend.
  function submit() {
    if (!orderRef || !chosenItem || !consent) return;
    create.mutate(
      { order_ref: orderRef, item_id: chosenItem.item_id ?? null, dish_name: chosenItem.name, rating, review: reviewTrimmed, share_confirmed: true },
      { onSuccess: (response) => setResult(response) },
    );
  }

  if (result) {
    return (
      <div className="max-w-2xl">
        <PageHeader title="Find shared" description={result.message} />
        <section className="rounded-[var(--radius-card)] bg-surface p-5 shadow-[var(--shadow-card)] sm:p-6" aria-live="polite">
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="text-xl font-bold">{result.dish_name}</h2>
            <FindStatusPill status={result.status} />
          </div>
          <p className="text-sm text-ink-2">{result.restaurant_name}</p>
          <PunchCard className="mt-5" findId={result.id} verified={result.verified_purchase_count} required={result.required_purchase_count} published={result.status === "published"} />
          {result.verification_message ? <p className="mt-4 text-[0.9375rem]">{result.verification_message}</p> : null}
          <p className="mt-4 rounded-[var(--radius-control)] bg-kraft px-4 py-3 text-sm text-ink-2">
            A find becomes public only after <strong className="text-ink">three separate delivered orders</strong> of this dish are verified. Good and bad reviews go through exactly the same check.
          </p>
          <div className="mt-5 flex flex-wrap gap-2">
            <Button asChild><Link to="/activity">See my reviews</Link></Button>
            <Button asChild variant="secondary"><Link to="/finds">Browse Campus Finds</Link></Button>
          </div>
        </section>
      </div>
    );
  }

  return (
    <div className="max-w-2xl">
      <PageHeader title="Share a Campus Find" description="Review a dish you ordered on Swiggy. It's published once three separate delivered orders of it are verified." backTo="/finds" backLabel="Campus Finds" />

      <ol className="mb-6 flex items-center gap-1.5" aria-label={`Step ${step + 1} of ${STEPS.length}`}>
        {STEPS.map((label, index) => (
          <li key={label} className="flex flex-1 flex-col gap-1.5">
            <span className={cn("h-1.5 rounded-full transition-colors duration-200", index <= step ? "bg-orange" : "bg-line")} aria-hidden />
            <span className={cn("text-xs font-semibold", index === step ? "text-ink" : "text-ink-3")} aria-current={index === step ? "step" : undefined}>{label}</span>
          </li>
        ))}
      </ol>

      <section className="rounded-[var(--radius-card)] bg-surface p-5 shadow-[var(--shadow-card)] sm:p-6">
        {step === 0 ? (
          <>
            <h2 className="text-xl font-bold">Which order was it?</h2>
            <p className="mt-1 text-sm text-ink-2">Only delivered orders can be verified.</p>
            <div className="mt-4">
              {orders.isPending ? (
                <div className="space-y-3">{Array.from({ length: 3 }, (_, i) => <Skeleton key={i} className="h-20 w-full rounded-[var(--radius-card)]" />)}</div>
              ) : orders.isError ? (
                <ErrorState error={toApiError(orders.error)} onRetry={() => void orders.refetch()} />
              ) : orders.data.orders.length === 0 ? (
                <EmptyState icon={<Receipt className="size-6" />} title="No Swiggy orders yet">Order on Swiggy first, then come back to review a dish.</EmptyState>
              ) : (
                <>
                  <SourceTag source={orders.data.data_source} />
                  <ul className="mt-3 space-y-3">
                    {orders.data.orders.map((order) => (
                      <li key={order.order_ref} className={cn(!looksDelivered(order) && "opacity-80")}>
                        <OrderListItem order={order} selected={order.order_ref === orderRef} onSelect={() => { setOrderRef(order.order_ref); setDishKey(null); }} />
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </div>
          </>
        ) : null}

        {step === 1 ? (
          <>
            <h2 className="text-xl font-bold">Which dish are you reviewing?</h2>
            <div className="mt-4">
              {details.isPending ? (
                <Skeleton className="h-40 w-full" />
              ) : details.isError ? (
                <ErrorState error={toApiError(details.error)} onRetry={() => void details.refetch()} />
              ) : !eligible ? (
                <div className="rounded-[var(--radius-control)] bg-amber-tint px-4 py-3 text-sm text-amber"><p className="font-semibold">This order can't be used for a review.</p><p>{details.data.eligibility_reason}</p></div>
              ) : (
                <fieldset>
                  <legend className="sr-only">Purchased dishes in {details.data.restaurant_name}</legend>
                  <p className="mb-3 text-sm text-ink-2">From {details.data.restaurant_name ?? "this restaurant"}</p>
                  <div className="space-y-2">
                    {items.map((item, index) => {
                      const key = itemKey(item, index);
                      return (
                        <label key={key} className={cn("pressable flex cursor-pointer items-center gap-3 rounded-[var(--radius-control)] border p-3.5", dishKey === key ? "border-ink bg-orange-tint" : "border-line [@media(hover:hover)]:hover:border-line-strong")}>
                          <input type="radio" name="dish" value={key} checked={dishKey === key} onChange={() => setDishKey(key)} className="size-4 accent-[var(--color-orange-ink)]" />
                          <span className="min-w-0 flex-1 font-semibold">{item.name}</span>
                          <VegMark isVeg={item.is_veg} />
                          {item.quantity ? <span className="tabular text-sm text-ink-3">×{item.quantity}</span> : null}
                        </label>
                      );
                    })}
                  </div>
                </fieldset>
              )}
            </div>
          </>
        ) : null}

        {step === 2 ? (
          <>
            <h2 className="text-xl font-bold">How was the {chosenItem?.name}?</h2>
            <p className="mt-1 text-sm text-ink-2">Be honest — low ratings are verified and shown exactly like high ones.</p>
            <div className="mt-4"><RatingInput value={rating} onChange={setRating} /></div>
          </>
        ) : null}

        {step === 3 ? (
          <FieldShell label={<span className="font-display text-xl font-bold">What should classmates know?</span>} hint={`${reviewTrimmed.length}/${LIMITS.reviewMax} characters. Taste, portion, value — whatever helped you decide.`} error={review.length > LIMITS.reviewMax ? `Keep it under ${LIMITS.reviewMax} characters.` : null}>
            {({ inputId, describedBy, invalid }) => (
              <TextArea id={inputId} value={review} onChange={(e) => setReview(e.target.value)} maxLength={LIMITS.reviewMax} rows={5} aria-describedby={describedBy} aria-invalid={invalid} placeholder="Generous portion, a bit spicy, easily worth it for lunch…" />
            )}
          </FieldShell>
        ) : null}

        {step === 4 ? (
          <>
            <h2 className="text-xl font-bold">Share it?</h2>
            <dl className="mt-4 grid gap-1 rounded-[var(--radius-control)] bg-kraft px-4 py-3 text-sm">
              <div className="flex gap-2"><dt className="text-ink-2">Dish</dt><dd className="font-semibold">{chosenItem?.name}</dd></div>
              <div className="flex gap-2"><dt className="text-ink-2">Rating</dt><dd className="font-semibold">{rating} of 5</dd></div>
              <div className="flex gap-2"><dt className="shrink-0 text-ink-2">Review</dt><dd className="line-clamp-3">{reviewTrimmed}</dd></div>
            </dl>
            <label className="mt-4 flex cursor-pointer items-start gap-3 rounded-[var(--radius-control)] border border-line-strong p-3.5">
              <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} className="mt-0.5 size-5 shrink-0 accent-[var(--color-orange-ink)]" />
              <span className="text-[0.9375rem]">I agree to share this dish, my rating, my review and the price I paid on NSUT Bites once it is verified. My name and order details are not shown.</span>
            </label>
            <p className="mt-3 flex gap-2 text-sm text-ink-2"><Info className="mt-0.5 size-4 shrink-0" aria-hidden />It stays private and pending until three separate delivered orders of this dish are verified.</p>
            {create.isError ? <div className="mt-4"><ErrorState error={toApiError(create.error)} compact /></div> : null}
          </>
        ) : null}

        <div className="mt-6 flex items-center justify-between gap-3">
          {step > 0 ? (
            <Button variant="ghost" onClick={() => setStep((value) => value - 1)}><ArrowLeft className="size-4" aria-hidden /> Back</Button>
          ) : <span />}
          {step < 4 ? (
            <Button
              onClick={() => setStep((value) => value + 1)}
              disabled={(step === 0 && !orderRef) || (step === 1 && (!eligible || !chosenItem)) || (step === 2 && rating === 0) || (step === 3 && (reviewTrimmed.length === 0 || review.length > LIMITS.reviewMax))}
            >
              Continue <ArrowRight className="size-4" aria-hidden />
            </Button>
          ) : (
            <Button onClick={submit} disabled={!consent} loading={create.isPending} loadingText="Checking your orders…">Share find</Button>
          )}
        </div>
      </section>
    </div>
  );
}
