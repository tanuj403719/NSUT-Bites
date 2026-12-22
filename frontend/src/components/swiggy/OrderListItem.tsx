import { ChevronRight, Store } from "lucide-react";
import { Tag } from "@/components/ui/Tag";
import type { OrderSummary } from "@/types/api";
import { formatProviderValue } from "@/utils/money";
import { looksDelivered, orderTimeText } from "@/utils/orders";
import { cn } from "@/utils/cn";

// One past order as a selectable row: restaurant, what was ordered, status, time and the total as listed.
export function OrderListItem({ order, selected, onSelect }: { order: OrderSummary; selected: boolean; onSelect: () => void }) {
  const status = order.order_delivery_status || order.order_status;
  return (
    <button
      type="button"
      onClick={onSelect}
      aria-current={selected || undefined}
      className={cn(
        "pressable flex w-full cursor-pointer items-start gap-3 rounded-[var(--radius-card)] border bg-surface p-4 text-left",
        selected ? "border-ink shadow-[0_0_0_1px_var(--color-ink)]" : "border-line [@media(hover:hover)]:hover:border-line-strong",
      )}
    >
      <span className="grid size-10 shrink-0 place-items-center rounded-full bg-kraft text-ink-2"><Store className="size-5" aria-hidden /></span>
      <span className="min-w-0 flex-1">
        <span className="block truncate font-semibold">{order.restaurant_name ?? "Restaurant"}</span>
        {order.ordered_items_text ? <span className="mt-0.5 line-clamp-2 block text-sm text-ink-2">{order.ordered_items_text}</span> : null}
        <span className="mt-2 flex flex-wrap items-center gap-2 text-[0.8125rem] text-ink-3">
          {status ? <Tag tone={looksDelivered(order) ? "green" : "neutral"}>{status}</Tag> : null}
          {order.ordered_time ? <span>{orderTimeText(order.ordered_time)}</span> : null}
          {order.order_total ? <span className="tabular font-semibold text-ink-2">Total as listed: {formatProviderValue(order.order_total)}</span> : null}
        </span>
      </span>
      <ChevronRight className="mt-2 size-5 shrink-0 text-ink-3" aria-hidden />
    </button>
  );
}
