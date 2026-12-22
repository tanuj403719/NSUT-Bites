import type { MenuCategoryResponse } from "@/types/api";

// True when Swiggy sent only part of a menu section. Its live menu sends at most 10 dishes per
// section and says so with total_items / has_more_items; there is no way to fetch the rest.
export function isPartialSection(category: MenuCategoryResponse): boolean {
  const shown = category.items?.length ?? 0;
  return category.has_more_items === true || (typeof category.total_items === "number" && category.total_items > shown);
}
