import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { queryKeys } from "@/config/queryKeys";
import * as drops from "@/services/campusDropService";
import type { BasketItemRequest, BasketResponse, CampusDropCancel, CampusDropCreate, DropFilters, MenuItemCreate } from "@/types/api";

// The campus's pickup points.
export function usePickupPoints() {
  return useQuery({ queryKey: queryKeys.pickupPoints, queryFn: drops.getPickupPoints, staleTime: 5 * 60_000 });
}

// Campus drops for the given filters.
export function useDrops(filters: DropFilters) {
  return useQuery({ queryKey: queryKeys.drops(filters), queryFn: () => drops.getDrops(filters) });
}

// The drops the student joined.
export function useMyDrops() {
  return useQuery({ queryKey: queryKeys.myDrops, queryFn: drops.getMyDrops });
}

// One drop.
export function useDrop(dropId: string) {
  return useQuery({ queryKey: queryKeys.drop(dropId), queryFn: () => drops.getDrop(dropId) });
}

// The drop's simulated menu (only needed once the student has joined).
export function useDropMenu(dropId: string, enabled: boolean) {
  return useQuery({ queryKey: queryKeys.dropMenu(dropId), queryFn: () => drops.getDropMenu(dropId), enabled });
}

// The student's own basket for the drop.
export function useBasket(dropId: string, enabled = true) {
  return useQuery({ queryKey: queryKeys.basket(dropId), queryFn: () => drops.getBasket(dropId), enabled });
}

// Refreshes everything that shows a drop's counts or the student's place in it.
function invalidateDrop(queryClient: ReturnType<typeof useQueryClient>, dropId: string) {
  void queryClient.invalidateQueries({ queryKey: queryKeys.drop(dropId) });
  void queryClient.invalidateQueries({ queryKey: queryKeys.dropsAll });
  void queryClient.invalidateQueries({ queryKey: queryKeys.myDrops });
  void queryClient.invalidateQueries({ queryKey: queryKeys.basket(dropId) });
}

// Joins or leaves a drop; the backend's answer replaces the cached drop.
export function useJoinDrop(dropId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (join: boolean) => drops.setJoined(dropId, join),
    onSuccess: (drop) => {
      queryClient.setQueryData(queryKeys.drop(dropId), drop);
      invalidateDrop(queryClient, dropId);
    },
  });
}

// Stores a basket answer from the backend (the only source of prices and totals).
function storeBasket(queryClient: ReturnType<typeof useQueryClient>, dropId: string, basket: BasketResponse) {
  queryClient.setQueryData(queryKeys.basket(dropId), basket);
  void queryClient.invalidateQueries({ queryKey: queryKeys.drop(dropId) });
}

// Replaces the basket with dish ids + quantities.
export function useReplaceBasket(dropId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (items: BasketItemRequest[]) => drops.replaceBasket(dropId, items),
    onSuccess: (basket) => storeBasket(queryClient, dropId, basket),
  });
}

// Confirms the basket for the simulation.
export function useConfirmBasket(dropId: string) {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn: () => drops.confirmBasket(dropId), onSuccess: (basket) => storeBasket(queryClient, dropId, basket) });
}

// Removes the basket.
export function useDeleteBasket(dropId: string) {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn: () => drops.deleteBasket(dropId), onSuccess: (basket) => storeBasket(queryClient, dropId, basket) });
}

// ---------- operator ----------

// Creates a drop and refreshes the lists.
export function useCreateDrop() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: CampusDropCreate) => drops.createDrop(body),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["campus-drops"] }),
  });
}

// Adds a simulated dish to a drop's menu.
export function useAddMenuItem(dropId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: MenuItemCreate) => drops.addMenuItem(dropId, body),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: queryKeys.dropMenu(dropId) }),
  });
}

// Finalizes a drop.
export function useFinalizeDrop() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (dropId: string) => drops.finalizeDrop(dropId),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["campus-drops"] }),
  });
}

// Cancels a drop for an operational reason.
export function useCancelDrop() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ dropId, body }: { dropId: string; body: CampusDropCancel }) => drops.cancelDrop(dropId, body),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["campus-drops"] }),
  });
}
