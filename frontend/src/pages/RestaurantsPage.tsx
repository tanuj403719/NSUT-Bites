import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { Search, Store, UtensilsCrossed } from "lucide-react";
import { useMemo, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router";
import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { PageHeader } from "@/components/layout/PageHeader";
import { DishRow } from "@/components/restaurants/DishRow";
import { RestaurantCard } from "@/components/restaurants/RestaurantCard";
import { SourceTag } from "@/components/swiggy/SourceTag";
import { Button } from "@/components/ui/Button";
import { FilterChip } from "@/components/ui/Chip";
import { TextInput } from "@/components/ui/Field";
import { Skeleton } from "@/components/ui/Skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/Tabs";
import { queryKeys } from "@/config/queryKeys";
import { searchDishes, searchRestaurants } from "@/services/discoveryService";
import { toApiError } from "@/utils/errors";

// Live restaurant and dish discovery near campus (through the student's Swiggy connection, read-only).
export function RestaurantsPage() {
  const [params, setParams] = useSearchParams();
  const submitted = params.get("q")?.trim() ?? "";
  const mode = params.get("mode") === "dishes" ? "dishes" : "restaurants";
  const vegOnly = params.get("veg") === "1";
  const [text, setText] = useState(submitted);
  const [cuisine, setCuisine] = useState<string | null>(null);

  const restaurants = useInfiniteQuery({
    queryKey: queryKeys.restaurantSearch(submitted),
    queryFn: ({ pageParam, signal }) => searchRestaurants(submitted, pageParam, signal),
    initialPageParam: 0,
    getNextPageParam: (last) => (last.has_more && last.next_offset !== null && last.next_offset !== undefined ? last.next_offset : undefined),
    enabled: mode === "restaurants" && submitted.length > 0,
    staleTime: 2 * 60_000,
  });
  const dishes = useQuery({
    queryKey: queryKeys.dishSearch(submitted, vegOnly),
    queryFn: ({ signal }) => searchDishes(submitted, vegOnly, signal),
    enabled: mode === "dishes" && submitted.length > 0,
    staleTime: 2 * 60_000,
  });

  // Runs a search only when the student submits (no request per keystroke, to avoid needless Swiggy calls).
  function submit(event: FormEvent) {
    event.preventDefault();
    const next = new URLSearchParams(params);
    if (text.trim()) next.set("q", text.trim());
    else next.delete("q");
    setCuisine(null);
    setParams(next, { replace: true });
  }

  // Changes one URL setting (mode or veg filter).
  function setParam(key: string, value: string | null) {
    const next = new URLSearchParams(params);
    if (value === null) next.delete(key);
    else next.set(key, value);
    setParams(next, { replace: true });
  }

  const restaurantList = useMemo(() => restaurants.data?.pages.flatMap((page) => page.restaurants) ?? [], [restaurants.data]);
  const cuisines = useMemo(() => Array.from(new Set(restaurantList.flatMap((r) => r.cuisines ?? []))).slice(0, 10), [restaurantList]);
  const visibleRestaurants = cuisine ? restaurantList.filter((r) => r.cuisines?.includes(cuisine)) : restaurantList;
  const active = mode === "restaurants" ? restaurants : dishes;

  return (
    <>
      <PageHeader title="Restaurants & dishes" description="Swiggy listings near campus. The tag on the results says whether they are live or mock. NSUT Bites never orders or pays." backTo="/" backLabel="Home" />
      <form onSubmit={submit} role="search" className="mb-4 flex flex-col gap-3 sm:flex-row">
        <label className="relative flex-1">
          <span className="sr-only">Search Swiggy</span>
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-ink-2" aria-hidden />
          <TextInput type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder={mode === "dishes" ? "Search a dish, e.g. paneer roll…" : "Search restaurants, e.g. biryani…"} className="pl-9" autoComplete="off" />
        </label>
        <Button type="submit">Search</Button>
      </form>
      <div className="mb-6 flex flex-wrap items-center gap-3">
        <Tabs value={mode} onValueChange={(value) => setParam("mode", value === "dishes" ? "dishes" : null)}>
          <TabsList aria-label="Search for">
            <TabsTrigger value="restaurants"><Store className="size-4" aria-hidden /> Restaurants</TabsTrigger>
            <TabsTrigger value="dishes"><UtensilsCrossed className="size-4" aria-hidden /> Dishes</TabsTrigger>
          </TabsList>
        </Tabs>
        {mode === "dishes" ? <FilterChip selected={vegOnly} onClick={() => setParam("veg", vegOnly ? null : "1")}>Veg only</FilterChip> : null}
        {active.data ? <SourceTag source={mode === "restaurants" ? (restaurants.data?.pages[0]?.data_source ?? "swiggy_live") : (dishes.data?.data_source ?? "swiggy_live")} /> : null}
      </div>

      {!submitted ? (
        <EmptyState icon={<Search className="size-6" />} title="Search Swiggy near campus">Type a dish or restaurant and press Search. Results come live from Swiggy through your connected account.</EmptyState>
      ) : active.isPending ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-64 rounded-[var(--radius-card)]" />)}</div>
      ) : active.isError ? (
        <ErrorState error={toApiError(active.error)} onRetry={() => void active.refetch()} />
      ) : mode === "restaurants" ? (
        <>
          {cuisines.length > 1 ? (
            <div className="-mx-4 mb-4 flex gap-2 overflow-x-auto px-4 pb-1 [scrollbar-width:none] md:mx-0 md:flex-wrap md:px-0" role="group" aria-label="Filter these results by cuisine">
              <FilterChip selected={!cuisine} onClick={() => setCuisine(null)}>All cuisines</FilterChip>
              {cuisines.map((name) => <FilterChip key={name} selected={cuisine === name} onClick={() => setCuisine(cuisine === name ? null : name)}>{name}</FilterChip>)}
            </div>
          ) : null}
          {visibleRestaurants.length === 0 ? (
            <EmptyState icon={<Store className="size-6" />} title={`No restaurants found for “${submitted}”`}>Try a broader word, like “pizza” or “north indian”.</EmptyState>
          ) : (
            <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{visibleRestaurants.map((restaurant, index) => <li key={restaurant.restaurant_id ?? `${restaurant.name}-${index}`}><RestaurantCard restaurant={restaurant} /></li>)}</ul>
          )}
          {restaurants.hasNextPage ? <div className="mt-6 flex justify-center"><Button variant="secondary" loading={restaurants.isFetchingNextPage} onClick={() => void restaurants.fetchNextPage()}>Load more restaurants</Button></div> : null}
        </>
      ) : dishes.data && dishes.data.items.length > 0 ? (
        <section className="rounded-[var(--radius-card)] bg-surface px-5 shadow-[var(--shadow-card)]">
          <ul className="divide-y divide-line">{dishes.data.items.map((item, index) => <li key={item.menu_item_id ?? `${item.name}-${index}`}><DishRow item={item} showRestaurant /></li>)}</ul>
        </section>
      ) : (
        <EmptyState icon={<UtensilsCrossed className="size-6" />} title={`No dishes found for “${submitted}”`}>Try another dish name{vegOnly ? " or turn off Veg only" : ""}.</EmptyState>
      )}
      {submitted ? <p className="mt-6 text-[0.8125rem] text-ink-3">Swiggy menu prices are shown exactly as listed; their unit isn't confirmed, so NSUT Bites doesn't convert them.</p> : null}
    </>
  );
}
