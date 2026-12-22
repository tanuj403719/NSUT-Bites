import { apiClient } from "@/services/apiClient";
import { noteSwiggyCooldown } from "@/utils/swiggyCooldown";
import type { SwiggyConnectResponse, SwiggyDisconnectResponse, SwiggyStatusResponse } from "@/types/api";

// POST /swiggy/connect: starts Swiggy's own OAuth login and returns the page to open (no token reaches us).
export async function startSwiggyConnection(): Promise<SwiggyConnectResponse> {
  return (await apiClient.post<SwiggyConnectResponse>("/swiggy/connect")).data;
}

// GET /swiggy/status: whether this user's Swiggy connection is active, and any rate-limit pause still running
// (the pause is copied into the shared on-screen cooldown).
export async function getSwiggyStatus(): Promise<SwiggyStatusResponse> {
  const status = (await apiClient.get<SwiggyStatusResponse>("/swiggy/status")).data;
  noteSwiggyCooldown(status.cooldown_seconds);
  return status;
}

// DELETE /swiggy/connection: forgets the connection in NSUT Bites (optionally also signs out at Swiggy).
export async function disconnectSwiggy(revokeAtSwiggy: boolean): Promise<SwiggyDisconnectResponse> {
  const params = { revoke_at_swiggy: revokeAtSwiggy };
  return (await apiClient.delete<SwiggyDisconnectResponse>("/swiggy/connection", { params })).data;
}
