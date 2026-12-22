import { apiClient } from "@/services/apiClient";
import type { OrderDetailsResponse, OrderHistoryResponse } from "@/types/api";

// GET /swiggy/orders: the student's recent Swiggy orders with short-lived references (order_ref).
export async function getOrders(limit: number): Promise<OrderHistoryResponse> {
  return (await apiClient.get<OrderHistoryResponse>("/swiggy/orders", { params: { limit } })).data;
}

// GET /swiggy/orders/{order_ref}: safe details of one order (no address, phone or payment data).
export async function getOrderDetails(orderRef: string): Promise<OrderDetailsResponse> {
  return (await apiClient.get<OrderDetailsResponse>(`/swiggy/orders/${encodeURIComponent(orderRef)}`)).data;
}
