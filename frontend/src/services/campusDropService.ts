import { apiClient } from "@/services/apiClient";
import type {
  BasketItemRequest,
  BasketResponse,
  CampusDropActionResponse,
  CampusDropCancel,
  CampusDropCreate,
  CampusDropListResponse,
  CampusDropMineResponse,
  CampusDropResponse,
  DropFilters,
  DropMenuItem,
  MenuItemCreate,
  MenuListResponse,
  PickupPointListResponse,
} from "@/types/api";

// GET /campus/pickup-points: the campus's active (proposed prototype) pickup points.
export async function getPickupPoints(): Promise<PickupPointListResponse> {
  return (await apiClient.get<PickupPointListResponse>("/campus/pickup-points")).data;
}

// GET /campus-drops: drops of the student's campus, soonest pickup first.
export async function getDrops(filters: DropFilters, limit = 50): Promise<CampusDropListResponse> {
  const params: Record<string, string | number> = { limit, offset: 0 };
  if (filters.status) params.status = filters.status;
  if (filters.pickup_point_id) params.pickup_point_id = filters.pickup_point_id;
  return (await apiClient.get<CampusDropListResponse>("/campus-drops", { params })).data;
}

// GET /campus-drops/me: the drops the student has joined.
export async function getMyDrops(): Promise<CampusDropMineResponse> {
  return (await apiClient.get<CampusDropMineResponse>("/campus-drops/me")).data;
}

// GET /campus-drops/{id}: one drop with live counts.
export async function getDrop(dropId: string): Promise<CampusDropResponse> {
  return (await apiClient.get<CampusDropResponse>(`/campus-drops/${dropId}`)).data;
}

// POST /campus-drops/{id}/join or /leave: records or withdraws ordering intent (not an order).
export async function setJoined(dropId: string, join: boolean): Promise<CampusDropActionResponse> {
  return (await apiClient.post<CampusDropActionResponse>(`/campus-drops/${dropId}/${join ? "join" : "leave"}`)).data;
}

// GET /campus-drops/{id}/menu: the drop's SIMULATED menu (prices in paise, not Swiggy prices).
export async function getDropMenu(dropId: string): Promise<MenuListResponse> {
  return (await apiClient.get<MenuListResponse>(`/campus-drops/${dropId}/menu`)).data;
}

// GET /campus-drops/{id}/basket: the student's OWN simulated basket with the backend's estimate.
export async function getBasket(dropId: string): Promise<BasketResponse> {
  return (await apiClient.get<BasketResponse>(`/campus-drops/${dropId}/basket`)).data;
}

// PUT /campus-drops/{id}/basket: replaces the basket. Only dish ids and quantities are sent; the backend
// looks up names and prices itself.
export async function replaceBasket(dropId: string, items: BasketItemRequest[]): Promise<BasketResponse> {
  const body = { items: items.map(({ menu_item_id, quantity }) => ({ menu_item_id, quantity })) };
  return (await apiClient.put<BasketResponse>(`/campus-drops/${dropId}/basket`, body)).data;
}

// POST /campus-drops/{id}/basket/confirm: explicit agreement to take part in the SIMULATION (no order, no payment).
export async function confirmBasket(dropId: string): Promise<BasketResponse> {
  return (await apiClient.post<BasketResponse>(`/campus-drops/${dropId}/basket/confirm`, { confirm_simulation: true })).data;
}

// DELETE /campus-drops/{id}/basket: removes the student's own basket before the cutoff.
export async function deleteBasket(dropId: string): Promise<BasketResponse> {
  return (await apiClient.delete<BasketResponse>(`/campus-drops/${dropId}/basket`)).data;
}

// ---------- operator-only (the backend refuses these for students) ----------

// POST /campus-drops: creates a drop on the operator's campus.
export async function createDrop(body: CampusDropCreate): Promise<CampusDropActionResponse> {
  return (await apiClient.post<CampusDropActionResponse>("/campus-drops", body)).data;
}

// POST /campus-drops/{id}/menu: adds a dish to the drop's simulated menu.
export async function addMenuItem(dropId: string, body: MenuItemCreate): Promise<DropMenuItem> {
  return (await apiClient.post<DropMenuItem>(`/campus-drops/${dropId}/menu`, body)).data;
}

// POST /campus-drops/{id}/finalize: closes booking after the cutoff and freezes simulated bills.
export async function finalizeDrop(dropId: string): Promise<CampusDropActionResponse> {
  return (await apiClient.post<CampusDropActionResponse>(`/campus-drops/${dropId}/finalize`)).data;
}

// POST /campus-drops/{id}/cancel: exceptional operational cancellation with a required reason.
export async function cancelDrop(dropId: string, body: CampusDropCancel): Promise<CampusDropActionResponse> {
  return (await apiClient.post<CampusDropActionResponse>(`/campus-drops/${dropId}/cancel`, body)).data;
}
