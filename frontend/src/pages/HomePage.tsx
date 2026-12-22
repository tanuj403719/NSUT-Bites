import { ArrowRight, Check, MapPin, Receipt, Search, Stamp, Store, Ticket } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { FindCard, FindCardSkeleton } from "@/components/campus-finds/FindCard";
import { DropTicket, DropTicketSkeleton } from "@/components/campus-drops/DropTicket";
import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { IllustrativeTag } from "@/components/swiggy/SourceTag";
import { Button } from "@/components/ui/Button";
import { Skeleton } from "@/components/ui/Skeleton";
import { env } from "@/config/env";
import { useAuth } from "@/context/AuthContext";
import { useFindsFeed } from "@/hooks/useCampusFinds";
import { useDrops, usePickupPoints } from "@/hooks/useCampusDrops";
import { useSwiggyCooldown } from "@/hooks/useSwiggyCooldown";
import { useSwiggyStatus } from "@/hooks/useSwiggyStatus";
import { toApiError } from "@/utils/errors";
import { cn } from "@/utils/cn";
import { formatCountdown } from "@/utils/time";
import pavBhajiPhoto from "@/assets/food/pav-bhaji.webp";

// "Good morning/afternoon/evening" by India time.
function greetingWord(): string {
  const hour = Number(new Intl.DateTimeFormat("en-IN", { timeZone: env.timezone, hour: "numeric", hourCycle: "h23" }).format(new Date()));
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

// A decorative (not data) punch card used on the Campus Finds entry: two stamps and one empty hole.
function PunchIllustration() {
  return (
    <div className="flex items-center gap-1.5" aria-hidden>
      {[true, true, false].map((stamped, index) => (
        <span key={index} className={cn("grid size-9 place-items-center rounded-full", stamped ? "-rotate-[8deg] border-2 border-orange-ink bg-orange-tint text-orange-ink" : "border-2 border-dashed border-line-strong bg-kraft")}>
          {stamped ? <Check className="size-4" strokeWidth={3} /> : null}
        </span>
      ))}
    </div>
  );
}

// Home: greeting, discovery search, the two core features, trending finds, upcoming drops and Swiggy shortcuts.
export function HomePage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const trending = useFindsFeed({ sort: "trending" }, 3);
  const drops = useDrops({ status: "open" });
  const swiggy = useSwiggyStatus();
  const swiggyCooldown = useSwiggyCooldown(); // seconds left in a Swiggy rate-limit pause (0 = none)
  const points = usePickupPoints();
  const pointNames = points.data?.items.map((point) => point.name.replace(/ (Common )?Pickup$/, "")).join(" · ");
  const firstName = user?.full_name.trim().split(/\s+/)[0] ?? "";

  // Opens restaurant & dish discovery for the typed words.
  function search(event: FormEvent) {
    event.preventDefault();
    const words = query.trim();
    navigate(words ? `/restaurants?q=${encodeURIComponent(words)}` : "/restaurants");
  }

  const trendingItems = trending.data?.pages.flatMap((page) => page.items) ?? [];
  const openDrops = drops.data?.items.filter((drop) => drop.booking_open).slice(0, 2) ?? [];
  return (
    <div className="flex flex-col gap-10">
      <section aria-labelledby="greeting" className="flex flex-col gap-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 id="greeting" className="text-[2.25rem] font-bold leading-[1.05] md:text-[2.75rem]">{greetingWord()}, {firstName}</h1>
            <p className="mt-2 inline-flex items-center gap-1.5 text-sm font-semibold text-ink-2"><MapPin className="size-4 text-orange-ink" aria-hidden />{env.campusLabel}<span className="font-normal text-ink-3"> · campus not verified</span></p>
          </div>
        </div>

        <div className="relative overflow-hidden rounded-[var(--radius-card)] bg-orange">
          <div className="grid items-stretch md:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
            <form onSubmit={search} role="search" className="flex flex-col justify-center gap-4 p-5 sm:p-7">
              <label htmlFor="home-search" className="font-display text-[1.625rem] font-bold leading-tight md:text-[2rem]">What are you eating today?</label>
              <div className="flex gap-2">
                <div className="relative min-w-0 flex-1">
                  <Search className="pointer-events-none absolute left-3.5 top-1/2 size-5 -translate-y-1/2 text-ink-2" aria-hidden />
                  <input id="home-search" type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Biryani, momos, a restaurant…" autoComplete="off" className="h-13 w-full rounded-[var(--radius-control)] border-0 bg-surface pl-11 pr-3 text-base text-ink placeholder:text-ink-3" />
                </div>
                <Button type="submit" variant="dark" size="lg" className="shrink-0">Search</Button>
              </div>
              <p className="text-sm font-medium">Restaurants and dishes near campus, read-only through Swiggy.</p>
            </form>
            <div className="relative hidden min-h-56 md:block">
              <img src={pavBhajiPhoto} alt="Pav bhaji on a steel plate" width={960} height={673} fetchPriority="high" className="absolute inset-0 size-full object-cover" />
              <IllustrativeTag className="absolute right-3 top-3" />
            </div>
          </div>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <Link to="/finds" className="pressable group flex flex-col gap-4 rounded-[var(--radius-card)] bg-surface p-5 shadow-[var(--shadow-card)] sm:p-6">
            <div className="flex items-start justify-between gap-4">
              <div>
                <h2 className="flex items-center gap-2 text-[1.5rem] font-bold leading-tight"><Stamp className="size-6 text-orange-ink" aria-hidden />Campus Finds</h2>
                <p className="mt-1 max-w-sm text-[0.9375rem] text-ink-2">Dishes classmates ordered three separate times — each stamp is a real delivered order.</p>
              </div>
              <ArrowRight className="mt-1 size-5 shrink-0 text-ink-3 transition-transform duration-150 [@media(hover:hover)]:group-hover:translate-x-0.5" aria-hidden />
            </div>
            <div className="tear-x" aria-hidden />
            <div className="flex items-center justify-between gap-3">
              <PunchIllustration />
              <span className="text-sm font-semibold text-orange-ink">Browse verified finds</span>
            </div>
          </Link>
          <Link to="/drops" className="pressable group relative flex flex-col gap-4 overflow-hidden rounded-[var(--radius-card)] bg-ink p-5 text-ground shadow-[var(--shadow-card)] sm:p-6">
            <div className="flex items-start justify-between gap-4">
              <div>
                <h2 className="flex items-center gap-2 text-[1.5rem] font-bold leading-tight"><Ticket className="size-6 text-orange" aria-hidden />Campus Drops</h2>
                <p className="mt-1 max-w-sm text-[0.9375rem] text-ground/80">Join a pickup slot, choose your own food, and split one group delivery estimate.</p>
              </div>
              <ArrowRight className="mt-1 size-5 shrink-0 text-ground/60 transition-transform duration-150 [@media(hover:hover)]:group-hover:translate-x-0.5" aria-hidden />
            </div>
            <div className="h-px bg-[linear-gradient(to_right,rgb(255_248_240/0.45)_50%,transparent_0)] bg-[length:10px_1px]" aria-hidden />
            <div className="flex items-center justify-between gap-3">
              <span className="min-w-0 truncate text-sm font-semibold text-ground/80">{pointNames || "Campus pickup points"}</span>
              <span className="text-sm font-semibold text-orange">See slots</span>
            </div>
          </Link>
        </div>
      </section>

      <section aria-labelledby="trending-heading">
        <div className="mb-4 flex items-end justify-between gap-3">
          <div>
            <h2 id="trending-heading" className="text-[1.375rem] font-bold">Trending this week</h2>
            <p className="text-sm text-ink-2">Published finds students found most helpful lately.</p>
          </div>
          <Link to="/finds?sort=trending" className="shrink-0 text-sm font-semibold text-orange-ink underline underline-offset-4">See all</Link>
        </div>
        {trending.isPending ? (
          <div className="grid gap-4 md:grid-cols-3">{Array.from({ length: 3 }, (_, i) => <FindCardSkeleton key={i} />)}</div>
        ) : trending.isError ? (
          <ErrorState error={toApiError(trending.error)} onRetry={() => void trending.refetch()} />
        ) : trendingItems.length === 0 ? (
          <EmptyState icon={<Stamp className="size-6" />} title="No published finds yet" action={<Button asChild variant="secondary"><Link to="/finds/new">Share a find</Link></Button>}>
            Finds appear here once a student's review is backed by three separate delivered orders. Yours could be the first.
          </EmptyState>
        ) : (
          <ul className="grid gap-4 md:grid-cols-3">{trendingItems.map((find) => <li key={find.id}><FindCard find={find} /></li>)}</ul>
        )}
      </section>

      <section aria-labelledby="drops-heading">
        <div className="mb-4 flex items-end justify-between gap-3">
          <div>
            <h2 id="drops-heading" className="text-[1.375rem] font-bold">Upcoming Campus Drops</h2>
            <p className="text-sm text-ink-2">Open pickup slots you can still join.</p>
          </div>
          <Link to="/drops" className="shrink-0 text-sm font-semibold text-orange-ink underline underline-offset-4">All drops</Link>
        </div>
        {drops.isPending ? (
          <div className="grid gap-5 lg:grid-cols-2"><DropTicketSkeleton /><DropTicketSkeleton /></div>
        ) : drops.isError ? (
          <ErrorState error={toApiError(drops.error)} onRetry={() => void drops.refetch()} />
        ) : openDrops.length === 0 ? (
          <EmptyState icon={<Ticket className="size-6" />} title="No open drops right now">When a campus operator schedules a pickup slot, it shows up here with its booking cutoff.</EmptyState>
        ) : (
          <ul className="grid gap-5 lg:grid-cols-2">{openDrops.map((drop) => <li key={drop.id}><DropTicket drop={drop} onCutoff={() => void drops.refetch()} /></li>)}</ul>
        )}
      </section>

      <section aria-labelledby="swiggy-heading" className="rounded-[var(--radius-card)] bg-kraft p-5 sm:p-6">
        <h2 id="swiggy-heading" className="text-[1.375rem] font-bold">Your Swiggy</h2>
        {swiggy.isPending ? (
          <Skeleton className="mt-3 h-11 w-64" />
        ) : (
          <div className="mt-3 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <p className="flex items-center gap-2 text-[0.9375rem] text-ink-2">
              <span aria-hidden className={cn("size-2.5 shrink-0 rounded-full", swiggy.data?.connected && swiggyCooldown <= 0 ? "bg-green" : "bg-amber-ink")} />
              {swiggy.isError ? "Couldn't check your Swiggy connection."
                : swiggyCooldown > 0 ? <span>Swiggy is limiting requests. Paused for <span className="font-semibold tabular-nums">{formatCountdown(swiggyCooldown)}</span>.</span>
                : swiggy.data?.connected ? "Connected — your past orders can verify your Campus Finds."
                : "Not connected. Connect to see past orders and share finds."}
            </p>
            <div className="flex shrink-0 flex-wrap gap-2">
              {swiggy.data?.connected ? (
                <Button asChild variant="secondary"><Link to="/orders"><Receipt className="size-4" aria-hidden /> Previous orders</Link></Button>
              ) : (
                <Button asChild><Link to="/swiggy">Connect Swiggy</Link></Button>
              )}
              <Button asChild variant="ghost"><Link to="/restaurants"><Store className="size-4" aria-hidden /> Restaurants</Link></Button>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
