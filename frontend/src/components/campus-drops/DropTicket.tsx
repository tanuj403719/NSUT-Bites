import { ArrowRight, Clock, MapPin } from "lucide-react";
import { Link } from "react-router";
import { Countdown } from "@/components/campus-drops/Countdown";
import { SeatStrip } from "@/components/campus-drops/SeatStrip";
import { DropStatusPill } from "@/components/ui/StatusPill";
import { Tag } from "@/components/ui/Tag";
import type { CampusDropResponse } from "@/types/api";
import { formatWindow } from "@/utils/time";

const STUB_HEIGHT = 60;

// A Campus Drop as a pickup ticket: the slot on top, a perforated tear, and a stub with the countdown.
export function DropTicket({ drop, onCutoff }: { drop: CampusDropResponse; onCutoff?: () => void }) {
  return (
    <div className="ticket-shadow h-full">
      <article className="ticket flex h-full flex-col" style={{ ["--notch-y" as string]: `calc(100% - ${STUB_HEIGHT}px)` }}>
        <div className="flex flex-1 flex-col gap-3 px-5 pb-4 pt-5">
          <div className="flex flex-wrap items-center gap-2">
            <DropStatusPill status={drop.status} bookingOpen={drop.booking_open} />
            {drop.is_joined_by_me ? <Tag tone="green">You're in</Tag> : null}
            {drop.restaurant_source === "demo" ? <Tag tone="ink">Demo drop</Tag> : null}
          </div>
          <div className="min-w-0">
            <h3 className="truncate text-[1.375rem] font-bold leading-tight">{drop.restaurant_name}</h3>
            <p className="truncate text-sm text-ink-2">{drop.title}</p>
          </div>
          <dl className="grid gap-1.5 text-sm">
            <div className="flex items-center gap-2"><dt><MapPin className="size-4 text-orange-ink" aria-label="Pickup point" /></dt><dd className="min-w-0 truncate font-semibold">{drop.pickup_point.name}</dd></div>
            <div className="flex items-center gap-2"><dt><Clock className="size-4 text-orange-ink" aria-label="Pickup window" /></dt><dd className="tabular">{formatWindow(drop.pickup_start, drop.pickup_end)}</dd></div>
          </dl>
          <SeatStrip joined={drop.participant_count} target={drop.target_participants} capacity={drop.capacity} compact className="mt-auto pt-1" />
        </div>
        <div className="tear-x mx-4" aria-hidden />
        <div className="flex items-center justify-between gap-3 px-5" style={{ height: STUB_HEIGHT }}>
          <Countdown cutoffIso={drop.booking_cutoff} bookingOpen={drop.booking_open} onReachZero={onCutoff} />
          <Link to={`/drops/${drop.id}`} className="pressable inline-flex h-9 items-center gap-1 rounded-full bg-ink px-3.5 text-sm font-semibold text-ground">
            {drop.is_joined_by_me ? "Open" : drop.can_join ? "View & join" : "View"} <ArrowRight className="size-4" aria-hidden />
            <span className="sr-only">{drop.restaurant_name} drop</span>
          </Link>
        </div>
      </article>
    </div>
  );
}

// A placeholder with the ticket's shape while drops load.
export function DropTicketSkeleton() {
  return (
    <div className="rounded-[var(--radius-card)] bg-surface p-5 shadow-[var(--shadow-card)]">
      <div className="skeleton h-6 w-24 rounded-full" />
      <div className="skeleton mt-4 h-6 w-2/3" />
      <div className="skeleton mt-3 h-4 w-1/2" />
      <div className="skeleton mt-5 h-3 w-full" />
      <div className="skeleton mt-6 h-9 w-full" />
    </div>
  );
}
