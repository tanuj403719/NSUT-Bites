import type { DropFilters, FindFilters } from "@/types/api";

// Every TanStack Query key in one place, so invalidation after a mutation is consistent.
export const queryKeys = {
  me: ["users", "me"] as const,
  swiggyStatus: ["swiggy", "status"] as const,
  orders: (limit: number) => ["swiggy", "orders", limit] as const,
  ordersAll: ["swiggy", "orders"] as const,
  orderDetails: (orderRef: string) => ["swiggy", "order", orderRef] as const,
  restaurantSearch: (query: string) => ["restaurants", "search", query] as const,
  dishSearch: (query: string, vegOnly: boolean) => ["dishes", "search", query, vegOnly] as const,
  restaurantMenu: (restaurantId: string, page: number) => ["restaurants", "menu", restaurantId, page] as const,
  findsFeedAll: ["campus-finds", "feed"] as const,
  findsFeed: (filters: FindFilters) => ["campus-finds", "feed", filters] as const,
  find: (findId: string) => ["campus-finds", "one", findId] as const,
  myFinds: ["campus-finds", "mine"] as const,
  pickupPoints: ["campus", "pickup-points"] as const,
  dropsAll: ["campus-drops", "list"] as const,
  drops: (filters: DropFilters) => ["campus-drops", "list", filters] as const,
  drop: (dropId: string) => ["campus-drops", "one", dropId] as const,
  myDrops: ["campus-drops", "mine"] as const,
  dropMenu: (dropId: string) => ["campus-drops", "menu", dropId] as const,
  basket: (dropId: string) => ["campus-drops", "basket", dropId] as const,
};
