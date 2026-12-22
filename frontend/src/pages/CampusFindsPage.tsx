import { Plus, Search, Stamp, X } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { FindCard, FindCardSkeleton } from "@/components/campus-finds/FindCard";
import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/Button";
import { FilterChip } from "@/components/ui/Chip";
import { SelectInput, TextInput } from "@/components/ui/Field";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { useFindsFeed } from "@/hooks/useCampusFinds";
import type { FindFilters, FindSort } from "@/types/api";
import { toApiError } from "@/utils/errors";

const SORTS: { value: FindSort; label: string }[] = [
  { value: "latest", label: "Newest" },
  { value: "trending", label: "Trending this week" },
  { value: "most_helpful", label: "Most helpful" },
  { value: "price_low_to_high", label: "Price: low to high" },
  { value: "rating_high_to_low", label: "Rating: high to low" },
];
const BUDGETS = [10000, 15000, 20000, 30000];
const RATINGS = [3, 4, 5];

// Reads a whole-number URL parameter, or undefined.
function readInt(value: string | null): number | undefined {
  const parsed = value ? Number(value) : NaN;
  return Number.isInteger(parsed) ? parsed : undefined;
}

// The Campus Finds feed: published, Repeat-3 verified reviews with search, filters, sorting and paging.
export function CampusFindsPage() {
  const [params, setParams] = useSearchParams();
  const [searchText, setSearchText] = useState(params.get("q") ?? "");
  const debouncedSearch = useDebouncedValue(searchText.trim(), 400);
  const sort = (SORTS.some((s) => s.value === params.get("sort")) ? params.get("sort") : "latest") as FindSort;
  const budget = readInt(params.get("budget"));
  const minRating = readInt(params.get("rating"));
  const filters: FindFilters = { sort, query: debouncedSearch || undefined, max_price_paise: budget, min_rating: minRating };
  const feed = useFindsFeed(filters);

  // Updates one URL parameter (so filters survive reloads and can be shared), keeping the others.
  function setParam(key: string, value: string | number | undefined) {
    const next = new URLSearchParams(params);
    if (value === undefined || value === "") next.delete(key);
    else next.set(key, String(value));
    setParams(next, { replace: true });
  }
  const hasFilters = Boolean(filters.query || budget || minRating);
  const items = feed.data?.pages.flatMap((page) => page.items) ?? [];
  const total = feed.data?.pages[0]?.total ?? 0;

  return (
    <>
      <PageHeader
        title="Campus Finds"
        description="Dishes classmates ordered three separate times — each stamp is a verified delivered order."
        actions={<Button asChild><Link to="/finds/new"><Plus className="size-4" aria-hidden /> Share a find</Link></Button>}
      />

      <section aria-label="Search and filters" className="mb-6 flex flex-col gap-4 rounded-[var(--radius-card)] bg-kraft p-4 sm:p-5">
        <div className="flex flex-col gap-3 sm:flex-row">
          <label className="relative flex-1">
            <span className="sr-only">Search dishes or restaurants</span>
            <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-ink-2" aria-hidden />
            <TextInput type="search" value={searchText} onChange={(e) => { setSearchText(e.target.value); setParam("q", e.target.value.trim() || undefined); }} placeholder="Search a dish or restaurant…" className="pl-9" autoComplete="off" />
          </label>
          <label className="sm:w-60">
            <span className="sr-only">Sort by</span>
            <SelectInput value={sort} onChange={(e) => setParam("sort", e.target.value === "latest" ? undefined : e.target.value)}>
              {SORTS.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
            </SelectInput>
          </label>
        </div>
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:gap-6">
          <div className="flex min-w-0 items-center gap-2" role="group" aria-label="Paid for the dish">
            <span className="w-20 shrink-0 text-[0.8125rem] font-semibold text-ink-2 lg:w-auto">Dish price</span>
            <div className="-my-1 flex gap-2 overflow-x-auto py-1 [scrollbar-width:none]">
              {BUDGETS.map((paise) => (
                <FilterChip key={paise} selected={budget === paise} onClick={() => setParam("budget", budget === paise ? undefined : paise)}>Under ₹{paise / 100}</FilterChip>
              ))}
            </div>
          </div>
          <div className="flex min-w-0 items-center gap-2" role="group" aria-label="Minimum rating">
            <span className="w-20 shrink-0 text-[0.8125rem] font-semibold text-ink-2 lg:w-auto">Rating</span>
            <div className="-my-1 flex gap-2 overflow-x-auto py-1 [scrollbar-width:none]">
              {RATINGS.map((stars) => (
                <FilterChip key={stars} selected={minRating === stars} onClick={() => setParam("rating", minRating === stars ? undefined : stars)}>{stars === 5 ? "5 only" : `${stars}+ stars`}</FilterChip>
              ))}
            </div>
          </div>
          {hasFilters ? (
            <Button variant="ghost" size="sm" className="self-start lg:ml-auto" onClick={() => { setSearchText(""); setParams(sort === "latest" ? {} : { sort }, { replace: true }); }}>
              <X className="size-4" aria-hidden /> Clear filters
            </Button>
          ) : null}
        </div>
      </section>

      <div aria-live="polite" className="sr-only">{feed.isSuccess ? `${total} finds` : ""}</div>
      {feed.isPending ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{Array.from({ length: 6 }, (_, i) => <FindCardSkeleton key={i} />)}</div>
      ) : feed.isError ? (
        <ErrorState error={toApiError(feed.error)} onRetry={() => void feed.refetch()} />
      ) : items.length === 0 ? (
        hasFilters ? (
          <EmptyState icon={<Search className="size-6" />} title="Nothing matches those filters" action={<Button variant="secondary" onClick={() => { setSearchText(""); setParams({}, { replace: true }); }}>Clear filters</Button>}>
            Try a higher budget or fewer stars.
          </EmptyState>
        ) : (
          <EmptyState icon={<Stamp className="size-6" />} title="No published finds yet" action={<Button asChild><Link to="/finds/new">Share your first find</Link></Button>}>
            A review goes public only after the same student has three separate delivered Swiggy orders of that dish. Share one from your order history and watch its punch card fill up.
          </EmptyState>
        )
      ) : (
        <>
          <p className="mb-3 text-sm font-medium text-ink-2"><span className="tabular">{total}</span> published {total === 1 ? "find" : "finds"}</p>
          <ul className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {items.map((find) => <li key={find.id}><FindCard find={find} /></li>)}
          </ul>
          {feed.hasNextPage ? (
            <div className="mt-6 flex justify-center">
              <Button variant="secondary" loading={feed.isFetchingNextPage} loadingText="Loading…" onClick={() => void feed.fetchNextPage()}>Load more finds</Button>
            </div>
          ) : null}
        </>
      )}
    </>
  );
}
