import { Store } from "lucide-react";
import { Link } from "react-router";
import { HelpfulButton } from "@/components/campus-finds/HelpfulButton";
import { PriceFacts } from "@/components/campus-finds/PriceFacts";
import { PunchCard } from "@/components/campus-finds/PunchCard";
import { RatingStars } from "@/components/ui/Rating";
import { VegMark } from "@/components/ui/VegMark";
import type { CampusFindResponse } from "@/types/api";
import { formatRelative } from "@/utils/time";

// One published Campus Find: the dish as the headline, the student's words, what they paid, and the stamp.
// Typographic on purpose: no stock photo, because this is a review of a real dish.
export function FindCard({ find }: { find: CampusFindResponse }) {
  return (
    <article className="flex h-full flex-col rounded-[var(--radius-card)] bg-surface shadow-[var(--shadow-card)]">
      <div className="flex flex-1 flex-col gap-3 px-5 pb-4 pt-5">
        <div className="flex items-center gap-2 text-[0.8125rem] font-medium text-ink-2">
          <Store className="size-3.5 shrink-0" aria-hidden />
          <span className="min-w-0 truncate">{find.restaurant_name ?? "Restaurant name unavailable"}</span>
          <VegMark isVeg={find.is_veg} className="ml-auto" />
        </div>
        <h3 className="text-[1.25rem] font-semibold leading-tight">
          <Link to={`/finds/${find.id}`} className="rounded-sm [@media(hover:hover)]:hover:text-orange-ink">
            {find.dish_name}
          </Link>
        </h3>
        <div className="flex items-center gap-2">
          <RatingStars rating={find.rating} />
          <span className="text-[0.8125rem] text-ink-3">{formatRelative(find.published_at ?? find.created_at)}</span>
        </div>
        <blockquote className="line-clamp-4 text-[0.9375rem] leading-relaxed text-ink">“{find.review}”</blockquote>
        <PriceFacts find={find} className="mt-auto pt-1" />
      </div>
      <div className="tear-x mx-5" aria-hidden />
      <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5">
        <PunchCard findId={find.id} verified={find.verified_purchase_count} required={find.required_purchase_count} published={find.status === "published"} size="sm" />
        {find.status === "published" ? (
          <HelpfulButton findId={find.id} count={find.helpful_count ?? 0} mine={find.is_mine} active={find.is_helpful_by_me ?? false} />
        ) : null}
      </div>
    </article>
  );
}

// A placeholder card with the same shape while the feed loads.
export function FindCardSkeleton() {
  return (
    <div className="rounded-[var(--radius-card)] bg-surface p-5 shadow-[var(--shadow-card)]">
      <div className="skeleton h-3.5 w-32" />
      <div className="skeleton mt-4 h-6 w-3/4" />
      <div className="skeleton mt-3 h-4 w-28" />
      <div className="skeleton mt-4 h-4 w-full" />
      <div className="skeleton mt-2 h-4 w-5/6" />
      <div className="skeleton mt-6 h-8 w-40" />
    </div>
  );
}
