import { Ban, CircleCheck, CircleDashed, Hourglass, Lock, Timer } from "lucide-react";
import type { ReactNode } from "react";
import { Tag, type TagTone } from "@/components/ui/Tag";
import type { BasketStatus, DropStatus, FindStatus } from "@/types/api";

const DROP: Record<DropStatus, { tone: TagTone; label: string; icon: ReactNode }> = {
  open: { tone: "orange", label: "Open", icon: <Timer className="size-3.5" aria-hidden /> },
  locked: { tone: "green", label: "Locked in", icon: <Lock className="size-3.5" aria-hidden /> },
  closed_empty: { tone: "neutral", label: "Closed — nobody joined", icon: <CircleDashed className="size-3.5" aria-hidden /> },
  cancelled: { tone: "red", label: "Cancelled", icon: <Ban className="size-3.5" aria-hidden /> },
};
const FIND: Record<FindStatus, { tone: TagTone; label: string; icon: ReactNode }> = {
  pending: { tone: "amber", label: "Pending verification", icon: <Hourglass className="size-3.5" aria-hidden /> },
  published: { tone: "green", label: "Published", icon: <CircleCheck className="size-3.5" aria-hidden /> },
};
const BASKET: Record<BasketStatus, { tone: TagTone; label: string }> = {
  not_created: { tone: "neutral", label: "No basket yet" },
  draft: { tone: "amber", label: "Draft" },
  confirmed: { tone: "green", label: "Confirmed" },
  finalized: { tone: "ink", label: "Finalized" },
};

// The status of a Campus Drop, in plain words. An "open" drop whose booking_open is false (cutoff passed,
// not finalized yet) says "Booking closed" instead of "Open".
export function DropStatusPill({ status, bookingOpen }: { status: DropStatus; bookingOpen?: boolean }) {
  const item = status === "open" && bookingOpen === false
    ? { tone: "amber" as TagTone, label: "Booking closed", icon: <Timer className="size-3.5" aria-hidden /> }
    : DROP[status];
  return <Tag tone={item.tone} icon={item.icon}>{item.label}</Tag>;
}

// The status of a Campus Find (pending verification or published).
export function FindStatusPill({ status }: { status: FindStatus }) {
  const item = FIND[status];
  return <Tag tone={item.tone} icon={item.icon}>{item.label}</Tag>;
}

// The status of a simulated basket.
export function BasketStatusPill({ status }: { status: BasketStatus }) {
  const item = BASKET[status];
  return <Tag tone={item.tone}>{item.label}</Tag>;
}
