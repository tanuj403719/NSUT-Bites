import { Receipt } from "lucide-react";
import type { CampusFindResponse } from "@/types/api";
import { formatPaise } from "@/utils/money";
import { cn } from "@/utils/cn";

// What the reviewer actually PAID on a past order, kept apart from today's prices:
// - the dish price (per item) when the backend knows it;
// - otherwise the whole-order total, clearly labelled (never passed off as the dish price);
// - a discount only when the backend confirmed one; it belongs to the WHOLE order, never to the dish.
// Nothing here is a live or current price.
export function PriceFacts({ find, className }: { find: Pick<CampusFindResponse, "item_price_paise" | "order_total_paise" | "discount_paise" | "quantity">; className?: string }) {
  const hasItem = find.item_price_paise !== null;
  const hasOrder = find.order_total_paise !== null;
  if (!hasItem && !hasOrder) {
    return <p className={cn("text-[0.8125rem] text-ink-3", className)}>Price from that order isn't available.</p>;
  }
  return (
    <dl className={cn("flex flex-wrap items-baseline gap-x-4 gap-y-1", className)}>
      {hasItem ? (
        <div className="flex items-baseline gap-1.5">
          <dt className="sr-only">Paid for this dish</dt>
          <dd className="tabular text-xl font-bold leading-none">{formatPaise(find.item_price_paise)}</dd>
          <span className="text-[0.8125rem] text-ink-2">paid for the dish{find.quantity && find.quantity > 1 ? ` (×${find.quantity})` : ""}</span>
        </div>
      ) : (
        <div className="flex items-baseline gap-1.5">
          <dt className="text-[0.8125rem] text-ink-2">Whole order</dt>
          <dd className="tabular text-base font-bold leading-none">{formatPaise(find.order_total_paise)}</dd>
          <span className="text-[0.8125rem] text-ink-3">(dish price unknown)</span>
        </div>
      )}
      {find.discount_paise ? (
        <div className="flex items-baseline gap-1.5 text-green">
          <dt className="text-[0.8125rem] font-medium">Discount on that whole order</dt>
          <dd className="tabular text-sm font-bold">{formatPaise(find.discount_paise)}</dd>
        </div>
      ) : null}
      <div className="flex w-full items-center gap-1.5 text-xs text-ink-3">
        <Receipt className="size-3.5" aria-hidden /> Paid on a past Swiggy order — not today's menu price.
      </div>
    </dl>
  );
}
