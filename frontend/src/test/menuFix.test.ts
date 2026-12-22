import { AxiosError, type AxiosResponse } from "axios";
import { describe, expect, it } from "vitest";
import { shouldRetry } from "@/config/queryRetry";
import type { MenuCategoryResponse } from "@/types/api";
import { isPartialSection } from "@/utils/menu";

// Builds an Axios error that carries an HTTP answer with the given status (like a real backend reply).
function httpError(status: number): AxiosError {
  const response = { status, statusText: "", headers: {}, config: {}, data: { detail: "x" } } as unknown as AxiosResponse;
  return new AxiosError("Request failed", "ERR_BAD_RESPONSE", undefined, undefined, response);
}

describe("query retry rule (regression: the menu 502 was requested twice per visit)", () => {
  it("does not repeat any answer from our backend, 5xx included", () => {
    for (const status of [400, 404, 409, 500, 502, 503, 504]) {
      expect(shouldRetry(0, httpError(status))).toBe(false);
    }
  });

  it("repeats once when no answer arrived at all (network blip or timeout)", () => {
    const networkError = new AxiosError("Network Error", "ERR_NETWORK");
    expect(shouldRetry(0, networkError)).toBe(true);
    expect(shouldRetry(1, networkError)).toBe(false);
  });

  it("never repeats errors that are not HTTP errors", () => {
    expect(shouldRetry(0, new Error("parse failure"))).toBe(false);
  });
});

describe("partial menu sections (Swiggy sends at most 10 dishes per section)", () => {
  const dish = { name: "Dish" };

  it("flags a section when Swiggy says more dishes exist", () => {
    const section: MenuCategoryResponse = { title: "Recommended", items: Array(10).fill(dish), total_items: 20, has_more_items: true };
    expect(isPartialSection(section)).toBe(true);
  });

  it("flags a section when the total is larger than what was sent, even without the flag", () => {
    expect(isPartialSection({ title: "Rolls", items: [dish], total_items: 3 })).toBe(true);
  });

  it("does not flag complete sections or sections that only hold sub-sections", () => {
    expect(isPartialSection({ title: "Combos", items: [dish, dish], total_items: 2, has_more_items: false })).toBe(false);
    expect(isPartialSection({ title: "Meals", items: [], subcategories: [{ title: "Thalis", items: [dish] }] })).toBe(false);
  });
});
