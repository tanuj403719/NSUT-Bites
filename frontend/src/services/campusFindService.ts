import { apiClient } from "@/services/apiClient";
import type {
  CampusFindActionResponse,
  CampusFindCreate,
  CampusFindFeedResponse,
  CampusFindMineResponse,
  CampusFindOwnerResponse,
  CampusFindResponse,
  CampusFindUpdate,
  FindFilters,
  HelpfulVoteResponse,
} from "@/types/api";

export const FEED_PAGE_SIZE = 12;

// GET /campus-finds: one page of PUBLISHED finds (the backend never returns pending ones here).
export async function getFindsFeed(filters: FindFilters, offset: number, limit = FEED_PAGE_SIZE): Promise<CampusFindFeedResponse> {
  const params: Record<string, string | number> = { sort: filters.sort, limit, offset };
  if (filters.query) params.query = filters.query;
  if (filters.max_price_paise !== undefined) params.max_price_paise = filters.max_price_paise;
  if (filters.min_rating !== undefined) params.min_rating = filters.min_rating;
  return (await apiClient.get<CampusFindFeedResponse>("/campus-finds", { params })).data;
}

// GET /campus-finds/{id}: one find (owners also get their verification details).
export async function getFind(findId: string): Promise<CampusFindResponse | CampusFindOwnerResponse> {
  return (await apiClient.get<CampusFindResponse | CampusFindOwnerResponse>(`/campus-finds/${findId}`)).data;
}

// GET /campus-finds/me: the student's own finds, pending and published.
export async function getMyFinds(): Promise<CampusFindMineResponse> {
  return (await apiClient.get<CampusFindMineResponse>("/campus-finds/me")).data;
}

// The backend lets ONE Repeat-3 verification run for up to 90 seconds (VERIFICATION_TIME_LIMIT_SECONDS in
// repeat_purchase_service.py), so only the two calls that verify wait that long plus a 10-second margin.
// Every other request keeps the normal 45-second timeout from apiClient.ts.
export const VERIFICATION_REQUEST_TIMEOUT_MS = 100_000;

// POST /campus-finds: shares a review of one dish from one of the student's own delivered orders.
// Only ids, the dish name from the order, rating, review and consent are sent: never prices or counts.
// It verifies the purchase on Swiggy, so it uses the longer verification timeout.
export async function createFind(body: CampusFindCreate): Promise<CampusFindActionResponse> {
  return (await apiClient.post<CampusFindActionResponse>("/campus-finds", body, { timeout: VERIFICATION_REQUEST_TIMEOUT_MS })).data;
}

// POST /campus-finds/{id}/verify: asks the backend to check the student's orders again (has a cooldown).
// Uses the longer verification timeout, like createFind.
export async function verifyFind(findId: string): Promise<CampusFindActionResponse> {
  return (await apiClient.post<CampusFindActionResponse>(`/campus-finds/${findId}/verify`, undefined, { timeout: VERIFICATION_REQUEST_TIMEOUT_MS })).data;
}

// PATCH /campus-finds/{id}: edits the rating and/or review text.
export async function updateFind(findId: string, body: CampusFindUpdate): Promise<CampusFindOwnerResponse> {
  return (await apiClient.patch<CampusFindOwnerResponse>(`/campus-finds/${findId}`, body)).data;
}

// DELETE /campus-finds/{id}: removes the student's own find.
export async function deleteFind(findId: string): Promise<void> {
  await apiClient.delete(`/campus-finds/${findId}`);
}

// PUT or DELETE /campus-finds/{id}/helpful: marks or unmarks a published find as helpful.
export async function setHelpful(findId: string, helpful: boolean): Promise<HelpfulVoteResponse> {
  const url = `/campus-finds/${findId}/helpful`;
  return (helpful ? await apiClient.put<HelpfulVoteResponse>(url) : await apiClient.delete<HelpfulVoteResponse>(url)).data;
}
