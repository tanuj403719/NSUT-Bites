import { QueryClient } from "@tanstack/react-query";
import { AxiosError, CanceledError } from "axios";
import { afterEach, describe, expect, it, vi } from "vitest";
import { shouldRetry } from "@/config/queryRetry";
import { apiClient } from "@/services/apiClient";
import { createFind, getMyFinds, verifyFind, VERIFICATION_REQUEST_TIMEOUT_MS } from "@/services/campusFindService";
import { getRestaurantMenu, searchDishes, searchRestaurants } from "@/services/discoveryService";
import { clearSwiggyDataCaches } from "@/utils/swiggyCache";

afterEach(() => vi.restoreAllMocks());

describe("Task 09A: cancelled requests", () => {
  it("never retries a request that was cancelled (page left or newer search)", () => {
    expect(shouldRetry(0, new CanceledError())).toBe(false);
    expect(shouldRetry(0, new AxiosError("canceled", "ERR_CANCELED"))).toBe(false);
  });

  it("passes TanStack Query's abort signal to every discovery request", async () => {
    const get = vi.spyOn(apiClient, "get").mockResolvedValue({ data: {} });
    const signal = new AbortController().signal;
    await searchRestaurants("thali", 0, signal);
    await searchDishes("dosa", true, signal);
    await getRestaurantMenu("1449669", 2, signal);
    expect(get).toHaveBeenCalledTimes(3);
    for (const call of get.mock.calls) expect(call[1]).toMatchObject({ signal });
  });
});

describe("Task 09A: Swiggy caches follow the connection", () => {
  it("drops orders, order details, restaurant and dish results, and keeps unrelated data", () => {
    const client = new QueryClient();
    const keep = [["swiggy", "status"], ["campus-finds", "mine"], ["campus-drops", "list"]];
    const drop = [["swiggy", "orders", 10], ["swiggy", "order", "ref-1"], ["restaurants", "search", "thali"],
      ["restaurants", "menu", "1449669", 1], ["dishes", "search", "dosa", false]];
    for (const key of [...keep, ...drop]) client.setQueryData(key, { cached: true });
    clearSwiggyDataCaches(client);
    for (const key of drop) expect(client.getQueryData(key)).toBeUndefined();
    for (const key of keep) expect(client.getQueryData(key)).toEqual({ cached: true });
  });
});

describe("Task 09A: Repeat-3 verification timeout", () => {
  it("gives only the two verifying calls the longer timeout; the global 45 s default is unchanged", async () => {
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({ data: {} });
    const get = vi.spyOn(apiClient, "get").mockResolvedValue({ data: {} });
    await createFind({ order_ref: "r", item_id: "i", dish_name: "Dal", rating: 5, review_text: "Good dal here.", consent: true } as never);
    await verifyFind("find-1");
    await getMyFinds();
    expect(VERIFICATION_REQUEST_TIMEOUT_MS).toBeGreaterThan(90_000);
    for (const call of post.mock.calls) expect(call[2]).toMatchObject({ timeout: VERIFICATION_REQUEST_TIMEOUT_MS });
    expect(get.mock.calls[0][1]?.timeout).toBeUndefined();
    expect(apiClient.defaults.timeout).toBe(45_000);
  });
});
