import type { OrderSummary } from "@/types/api";

// Shows the order time nicely when Swiggy sends a date we can read; otherwise exactly as received.
export function orderTimeText(value: string | null | undefined): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" }).format(date);
}

// True when Swiggy's status text says the order was delivered (display hint only; the backend decides eligibility).
export function looksDelivered(order: Pick<OrderSummary, "order_status" | "order_delivery_status">): boolean {
  const text = `${order.order_status ?? ""} ${order.order_delivery_status ?? ""}`;
  return /deliver/i.test(text) && !/not\s+deliver|undeliver/i.test(text);
}
