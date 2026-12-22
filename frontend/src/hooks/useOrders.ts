import { useQuery } from "@tanstack/react-query";
import { queryKeys } from "@/config/queryKeys";
import { getOrderDetails, getOrders } from "@/services/orderService";

export const ORDERS_LIMIT = 10;

// The student's recent Swiggy orders (kept fresh for a minute to avoid repeated Swiggy calls).
export function useOrders(enabled = true) {
  return useQuery({ queryKey: queryKeys.orders(ORDERS_LIMIT), queryFn: () => getOrders(ORDERS_LIMIT), staleTime: 60_000, enabled });
}

// Safe details of one order (only fetched once an order is selected).
export function useOrderDetails(orderRef: string | null) {
  return useQuery({
    queryKey: queryKeys.orderDetails(orderRef ?? ""),
    queryFn: () => getOrderDetails(orderRef as string),
    enabled: Boolean(orderRef),
    staleTime: 60_000,
    retry: false,
  });
}
