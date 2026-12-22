import { env } from "@/config/env";
import { apiClient } from "@/services/apiClient";
import type { MenuSearchResponse, RestaurantMenuResponse, RestaurantSearchResponse } from "@/types/api";

// The approximate campus location used as the search point for Swiggy discovery.
const campusLocation = { latitude: env.discoveryLatitude, longitude: env.discoveryLongitude };

// GET /restaurants/search: live restaurants near campus for a search word.
// "signal" comes from TanStack Query: leaving the page (or a newer search) cancels the unfinished request.
export async function searchRestaurants(query: string, offset = 0, signal?: AbortSignal): Promise<RestaurantSearchResponse> {
  const params = { query, offset, ...campusLocation };
  return (await apiClient.get<RestaurantSearchResponse>("/restaurants/search", { params, signal })).data;
}

// GET /menu/search: live dishes near campus for a search word (optionally vegetarian only). Cancellable via "signal".
export async function searchDishes(query: string, vegOnly: boolean, signal?: AbortSignal): Promise<MenuSearchResponse> {
  const params = { query, ...campusLocation, ...(vegOnly ? { veg_only: true } : {}) };
  return (await apiClient.get<MenuSearchResponse>("/menu/search", { params, signal })).data;
}

// GET /restaurants/{id}/menu: one page of a restaurant's live menu (paged by category). Cancellable via "signal".
export async function getRestaurantMenu(restaurantId: string, page = 1, signal?: AbortSignal): Promise<RestaurantMenuResponse> {
  const params = { page, page_size: 5, ...campusLocation };
  return (await apiClient.get<RestaurantMenuResponse>(`/restaurants/${encodeURIComponent(restaurantId)}/menu`, { params, signal })).data;
}
