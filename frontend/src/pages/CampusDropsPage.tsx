import { FlaskConical, MapPin, Ticket } from "lucide-react";
import { useSearchParams } from "react-router";
import { DropTicket, DropTicketSkeleton } from "@/components/campus-drops/DropTicket";
import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { PageHeader } from "@/components/layout/PageHeader";
import { FilterChip } from "@/components/ui/Chip";
import { Skeleton } from "@/components/ui/Skeleton";
import { useDrops, usePickupPoints } from "@/hooks/useCampusDrops";
import type { DropFilters, DropStatus } from "@/types/api";
import { toApiError } from "@/utils/errors";

const STATUS_FILTERS: { value: DropStatus | undefined; label: string }[] = [
  { value: "open", label: "Open" },
  { value: "locked", label: "Locked in" },
  { value: undefined, label: "All" },
];

// Campus Drops: the campus pickup points and the scheduled pickup slots students can join.
export function CampusDropsPage() {
  const [params, setParams] = useSearchParams();
  const pickupPointId = params.get("point") ?? undefined;
  const statusParam = params.get("status");
  const status = statusParam === "all" ? undefined : ((statusParam as DropStatus | null) ?? "open");
  const filters: DropFilters = { status, pickup_point_id: pickupPointId };
  const points = usePickupPoints();
  const drops = useDrops(filters);

  // Updates one URL parameter so the choice survives reloads.
  function setParam(key: string, value: string | undefined) {
    const next = new URLSearchParams(params);
    if (value === undefined) next.delete(key);
    else next.set(key, value);
    setParams(next, { replace: true });
  }

  return (
    <>
      <PageHeader title="Campus Drops" description="Join a pickup slot, choose your own food, and split one delivery estimate with everyone in it." />
      {/* The simulation notice sits at the top, where it can't be missed (it used to be small print at the bottom). */}
      <p role="note" className="mb-6 flex items-start gap-2.5 rounded-[var(--radius-control)] bg-kraft px-4 py-3 text-sm text-ink-2">
        <FlaskConical className="mt-0.5 size-4 shrink-0 text-ink" aria-hidden />
        <span><span className="font-semibold text-ink">Simulation.</span> Joining shows ordering intent only: NSUT Bites places no Swiggy order, takes no payment and arranges no delivery.</span>
      </p>

      <section aria-labelledby="pickup-heading" className="mb-6">
        <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
          <h2 id="pickup-heading" className="text-[1.375rem] font-bold">Pickup points</h2>
          <p className="text-[0.8125rem] text-ink-2">Proposed prototype locations — not approved by NSUT or Swiggy.</p>
        </div>
        {points.isPending ? (
          <div className="flex gap-2"><Skeleton className="h-11 w-40 rounded-full" /><Skeleton className="h-11 w-44 rounded-full" /></div>
        ) : points.isError ? (
          <ErrorState error={toApiError(points.error)} onRetry={() => void points.refetch()} compact />
        ) : (
          <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 [scrollbar-width:none] md:mx-0 md:flex-wrap md:px-0" role="group" aria-label="Filter by pickup point">
            <FilterChip selected={!pickupPointId} onClick={() => setParam("point", undefined)}>All points</FilterChip>
            {points.data.items.map((point) => (
              <FilterChip key={point.id} selected={pickupPointId === point.id} onClick={() => setParam("point", pickupPointId === point.id ? undefined : point.id)}>
                <MapPin className="size-3.5" aria-hidden /> {point.name}
              </FilterChip>
            ))}
          </div>
        )}
      </section>

      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-[1.375rem] font-bold">Upcoming slots</h2>
        <div className="flex gap-2" role="group" aria-label="Filter by status">
          {STATUS_FILTERS.map((option) => (
            <FilterChip key={option.label} selected={status === option.value} onClick={() => setParam("status", option.value === "open" ? undefined : (option.value ?? "all"))}>{option.label}</FilterChip>
          ))}
        </div>
      </div>

      {drops.isPending ? (
        <div className="grid gap-5 lg:grid-cols-2">{Array.from({ length: 4 }, (_, i) => <DropTicketSkeleton key={i} />)}</div>
      ) : drops.isError ? (
        <ErrorState error={toApiError(drops.error)} onRetry={() => void drops.refetch()} />
      ) : drops.data.items.length === 0 ? (
        <EmptyState icon={<Ticket className="size-6" />} title={status === "open" ? "No open Campus Drops right now" : "No Campus Drops match"}>
          Campus operators schedule drops at the pickup points above. When one opens, it appears here with its booking cutoff.
        </EmptyState>
      ) : (
        <ul className="grid gap-5 lg:grid-cols-2">
          {drops.data.items.map((drop) => <li key={drop.id}><DropTicket drop={drop} onCutoff={() => void drops.refetch()} /></li>)}
        </ul>
      )}
    </>
  );
}
