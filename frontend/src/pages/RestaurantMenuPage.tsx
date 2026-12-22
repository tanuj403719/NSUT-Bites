import { useQuery } from "@tanstack/react-query";
import { Clock, Star } from "lucide-react";
import { useState } from "react";
import { useParams } from "react-router";
import { ErrorState } from "@/components/feedback/ErrorState";
import { PageHeader } from "@/components/layout/PageHeader";
import { DishRow } from "@/components/restaurants/DishRow";
import { ProviderImage } from "@/components/restaurants/RestaurantCard";
import { SourceTag } from "@/components/swiggy/SourceTag";
import { Button } from "@/components/ui/Button";
import { Skeleton } from "@/components/ui/Skeleton";
import { queryKeys } from "@/config/queryKeys";
import { getRestaurantMenu } from "@/services/discoveryService";
import type { MenuCategoryResponse } from "@/types/api";
import { toApiError } from "@/utils/errors";
import { isPartialSection } from "@/utils/menu";

// One menu category, with its dishes and any sub-categories. If Swiggy sent only some of the section's
// dishes, a short note says so, so the list never looks complete when it is not.
function Category({ category, level = 2 }: { category: MenuCategoryResponse; level?: 2 | 3 }) {
  const Heading = level === 2 ? "h2" : "h3";
  const shown = category.items?.length ?? 0;
  return (
    <section className="rounded-[var(--radius-card)] bg-surface px-5 pt-4 shadow-[var(--shadow-card)]">
      <Heading className="text-lg font-bold">{category.title}</Heading>
      {category.items?.length ? <ul className="divide-y divide-line">{category.items.map((item, index) => <li key={item.menu_item_id ?? `${item.name}-${index}`}><DishRow item={item} /></li>)}</ul> : null}
      {isPartialSection(category) ? (
        <p className="pb-4 pt-1 text-[0.8125rem] text-ink-3">
          Swiggy shared <span className="tabular">{shown}</span>{typeof category.total_items === "number" ? <> of <span className="tabular">{category.total_items}</span></> : null} dishes in this section. The full list is in the Swiggy app.
        </p>
      ) : null}
      {category.subcategories?.map((sub) => <div key={sub.category_id ?? sub.title} className="pb-4"><Category category={sub} level={3} /></div>)}
    </section>
  );
}

// A restaurant's live Swiggy menu, a few categories per page (read-only).
export function RestaurantMenuPage() {
  const { restaurantId = "" } = useParams();
  const [page, setPage] = useState(1);
  const menu = useQuery({ queryKey: queryKeys.restaurantMenu(restaurantId, page), queryFn: ({ signal }) => getRestaurantMenu(restaurantId, page, signal), staleTime: 2 * 60_000 });

  if (menu.isPending) return <div className="space-y-4"><Skeleton className="h-40 w-full rounded-[var(--radius-card)]" /><Skeleton className="h-72 w-full rounded-[var(--radius-card)]" /></div>;
  if (menu.isError) return <ErrorState error={toApiError(menu.error)} onRetry={() => void menu.refetch()} />;
  const restaurant = menu.data.restaurant;
  return (
    <>
      <PageHeader backTo="/restaurants" backLabel="Restaurants" title={restaurant.name} description={restaurant.cuisines?.join(", ")} />
      <div className="mb-6 grid gap-4 sm:grid-cols-[12rem_minmax(0,1fr)] sm:items-center">
        <ProviderImage src={restaurant.image_url} name={restaurant.name} className="aspect-[16/10] w-full rounded-[var(--radius-card)] sm:aspect-square" />
        <div className="flex flex-wrap items-center gap-3 text-sm text-ink-2">
          <SourceTag source={menu.data.data_source} />
          {restaurant.rating ? <span className="inline-flex items-center gap-1 font-semibold text-ink"><Star className="size-4 fill-orange stroke-orange-ink" aria-hidden />{restaurant.rating.toFixed(1)}{restaurant.total_ratings ? <span className="font-normal text-ink-2">({restaurant.total_ratings})</span> : null}</span> : null}
          {restaurant.delivery_time_minutes ? <span className="inline-flex items-center gap-1"><Clock className="size-4" aria-hidden />{restaurant.delivery_time_minutes} min</span> : null}
          {restaurant.availability_status ? <span>{restaurant.availability_status}</span> : null}
          <p className="w-full text-[0.8125rem] text-ink-3">Prices are shown exactly as Swiggy lists them (unit not confirmed). Viewing only — no ordering here.</p>
        </div>
      </div>
      <div className="flex flex-col gap-4">
        {menu.data.categories.length === 0 ? <p className="text-ink-2">Swiggy returned no menu categories for this restaurant.</p> : menu.data.categories.map((category) => <Category key={category.category_id ?? category.title} category={category} />)}
      </div>
      <div className="mt-6 flex items-center justify-between gap-3">
        <Button variant="secondary" disabled={page <= 1} onClick={() => setPage((value) => value - 1)}>Previous</Button>
        <span className="tabular text-sm text-ink-2">Page {page}{menu.data.total_categories ? ` · ${menu.data.total_categories} categories` : ""}</span>
        <Button variant="secondary" disabled={!menu.data.has_more} onClick={() => setPage((value) => value + 1)}>More categories</Button>
      </div>
    </>
  );
}
