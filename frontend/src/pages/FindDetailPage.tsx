import { Store } from "lucide-react";
import { useParams } from "react-router";
import { HelpfulButton } from "@/components/campus-finds/HelpfulButton";
import { PriceFacts } from "@/components/campus-finds/PriceFacts";
import { PunchCard } from "@/components/campus-finds/PunchCard";
import { ErrorState } from "@/components/feedback/ErrorState";
import { PageHeader } from "@/components/layout/PageHeader";
import { RatingStars } from "@/components/ui/Rating";
import { Skeleton } from "@/components/ui/Skeleton";
import { FindStatusPill } from "@/components/ui/StatusPill";
import { VegMark } from "@/components/ui/VegMark";
import { useFind } from "@/hooks/useCampusFinds";
import type { CampusFindOwnerResponse } from "@/types/api";
import { toApiError } from "@/utils/errors";
import { formatDayTime } from "@/utils/time";

// One Campus Find in full, with its receipts and (for the owner) the verification details.
export function FindDetailPage() {
  const { findId = "" } = useParams();
  const query = useFind(findId);
  if (query.isPending) {
    return <div className="max-w-2xl space-y-4"><Skeleton className="h-8 w-2/3" /><Skeleton className="h-40 w-full" /></div>;
  }
  if (query.isError) return <ErrorState error={toApiError(query.error)} onRetry={() => void query.refetch()} />;
  const find = query.data;
  const owner = find.is_mine ? (find as CampusFindOwnerResponse) : null;
  return (
    <div className="max-w-2xl">
      <PageHeader backTo="/finds" backLabel="Campus Finds" title={find.dish_name} description={
        <span className="inline-flex items-center gap-1.5"><Store className="size-4" aria-hidden />{find.restaurant_name ?? "Restaurant name unavailable"}</span>
      } />
      <article className="rounded-[var(--radius-card)] bg-surface shadow-[var(--shadow-card)]">
        <div className="flex flex-col gap-4 p-5 sm:p-6">
          <div className="flex flex-wrap items-center gap-3">
            <RatingStars rating={find.rating} />
            <VegMark isVeg={find.is_veg} showText />
            <FindStatusPill status={find.status} />
          </div>
          <blockquote className="max-w-prose text-[1.0625rem] leading-relaxed">“{find.review}”</blockquote>
          <PriceFacts find={find} />
          <p className="text-[0.8125rem] text-ink-3">Historical prices from one of the reviewer's past orders — not a current price or a guaranteed offer. A discount, when shown, applied to that whole order, not to the dish.</p>
        </div>
        <div className="tear-x mx-5" aria-hidden />
        <div className="flex flex-wrap items-center justify-between gap-3 p-5 sm:px-6">
          <PunchCard findId={find.id} verified={find.verified_purchase_count} required={find.required_purchase_count} published={find.status === "published"} />
          {find.status === "published" ? <HelpfulButton findId={find.id} count={find.helpful_count ?? 0} mine={find.is_mine} active={find.is_helpful_by_me ?? false} /> : null}
        </div>
      </article>
      <p className="mt-4 text-[0.8125rem] text-ink-3">
        {find.published_at ? `Published ${formatDayTime(find.published_at)}.` : `Shared ${formatDayTime(find.created_at)}.`} {find.attribution ?? ""}
      </p>
      {owner?.verification_message ? (
        <p className="mt-3 rounded-[var(--radius-control)] bg-kraft px-4 py-3 text-sm text-ink-2"><span className="font-semibold text-ink">Verification: </span>{owner.verification_message}</p>
      ) : null}
    </div>
  );
}
