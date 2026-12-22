import { useQueryClient } from "@tanstack/react-query";
import { Receipt, Stamp } from "lucide-react";
import { useEffect } from "react";
import { Link, useSearchParams } from "react-router";
import { toast } from "sonner";
import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { PageHeader } from "@/components/layout/PageHeader";
import { OrderListItem } from "@/components/swiggy/OrderListItem";
import { SourceTag } from "@/components/swiggy/SourceTag";
import { Button } from "@/components/ui/Button";
import { Skeleton } from "@/components/ui/Skeleton";
import { VegMark } from "@/components/ui/VegMark";
import { queryKeys } from "@/config/queryKeys";
import { useOrderDetails, useOrders } from "@/hooks/useOrders";
import { formatProviderValue } from "@/utils/money";
import { toApiError } from "@/utils/errors";

// Previous Swiggy orders, with safe details of the selected one and a "Share as Campus Find" action.
export function OrdersPage() {
  const queryClient = useQueryClient();
  const [params, setParams] = useSearchParams();
  const selectedRef = params.get("ref");
  const orders = useOrders();
  const details = useOrderDetails(selectedRef);

  // An unknown or expired order reference: refresh the list and clear the selection.
  useEffect(() => {
    if (details.isError && toApiError(details.error).kind === "not-found") {
      toast.info("That order link expired, so your orders were refreshed.");
      setParams({}, { replace: true });
      void queryClient.invalidateQueries({ queryKey: queryKeys.ordersAll });
    }
  }, [details.isError, details.error, setParams, queryClient]);

  return (
    <>
      <PageHeader title="Previous orders" description="Your recent Swiggy orders. Pick a delivered one to share a dish as a Campus Find." backTo="/activity" backLabel="My Activity" />
      {orders.isPending ? (
        <div className="space-y-3">{Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-24 w-full rounded-[var(--radius-card)]" />)}</div>
      ) : orders.isError ? (
        <ErrorState error={toApiError(orders.error)} onRetry={() => void orders.refetch()} />
      ) : orders.data.orders.length === 0 ? (
        <EmptyState icon={<Receipt className="size-6" />} title="No Swiggy orders found">Orders you place in the Swiggy app will show up here.</EmptyState>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
          <section aria-label="Order list">
            <div className="mb-3 flex flex-wrap items-center gap-2">
              <SourceTag source={orders.data.data_source} />
              {orders.data.price_units_confirmed === false ? <span className="text-xs text-ink-3">Totals are shown exactly as Swiggy lists them.</span> : null}
            </div>
            <ul className="space-y-3">
              {orders.data.orders.map((order) => (
                <li key={order.order_ref}>
                  <OrderListItem order={order} selected={order.order_ref === selectedRef} onSelect={() => setParams({ ref: order.order_ref }, { replace: true })} />
                </li>
              ))}
            </ul>
          </section>
          <section aria-label="Order details" className="lg:sticky lg:top-24 lg:self-start" aria-live="polite">
            {!selectedRef ? (
              <div className="rounded-[var(--radius-card)] border border-dashed border-line-strong p-6 text-ink-2">Select an order to see what you bought.</div>
            ) : details.isPending ? (
              <Skeleton className="h-64 w-full rounded-[var(--radius-card)]" />
            ) : details.isError ? (
              <ErrorState error={toApiError(details.error)} onRetry={() => void details.refetch()} />
            ) : (
              <div className="rounded-[var(--radius-card)] bg-surface shadow-[var(--shadow-card)]">
                <div className="p-5">
                  <p className="text-sm text-ink-2">{details.data.order_status ?? "Status unavailable"}</p>
                  <h2 className="text-xl font-bold">{details.data.restaurant_name ?? "Restaurant"}</h2>
                  <ul className="mt-4 divide-y divide-line">
                    {details.data.items.map((item, index) => (
                      <li key={`${item.item_id ?? item.name}-${index}`} className="flex items-center justify-between gap-3 py-2.5">
                        <span className="flex min-w-0 items-center gap-2">
                          <VegMark isVeg={item.is_veg} />
                          <span className="min-w-0 truncate">{item.name}</span>
                          {item.quantity ? <span className="tabular shrink-0 text-sm text-ink-3">×{item.quantity}</span> : null}
                        </span>
                        {item.final_price !== null && item.final_price !== undefined ? <span className="tabular shrink-0 text-sm text-ink-2">{formatProviderValue(item.final_price)}</span> : null}
                      </li>
                    ))}
                  </ul>
                  {details.data.pricing.price_units_confirmed === false ? <p className="mt-3 text-xs text-ink-3">Amounts are shown exactly as Swiggy lists them; NSUT Bites doesn't convert them because their unit isn't confirmed.</p> : null}
                </div>
                <div className="tear-x mx-5" aria-hidden />
                <div className="flex flex-col gap-3 p-5">
                  <p className="text-sm text-ink-2">{details.data.eligibility_reason}</p>
                  {details.data.status_eligible_for_verified_review ? (
                    <Button asChild className="w-full sm:w-fit"><Link to={`/finds/new?order=${encodeURIComponent(details.data.order_ref)}`}><Stamp className="size-4" aria-hidden /> Share as Campus Find</Link></Button>
                  ) : null}
                </div>
              </div>
            )}
          </section>
        </div>
      )}
    </>
  );
}
