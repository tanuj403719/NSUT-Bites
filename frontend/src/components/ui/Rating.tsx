import { Star } from "lucide-react";
import { cn } from "@/utils/cn";

// Shows a 1–5 rating as stars, with the number spelled out for screen readers.
export function RatingStars({ rating, className }: { rating: number; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-0.5", className)} role="img" aria-label={`Rated ${rating} out of 5`}>
      {[1, 2, 3, 4, 5].map((value) => (
        <Star key={value} aria-hidden className={cn("size-4", value <= rating ? "fill-orange stroke-orange-ink" : "fill-transparent stroke-line-strong")} strokeWidth={1.6} />
      ))}
    </span>
  );
}

// Lets the student choose a 1–5 rating with a radio group (arrow keys work; each star is a 44px target).
export function RatingInput({ value, onChange, name = "rating" }: { value: number; onChange: (rating: number) => void; name?: string }) {
  const labels = ["Poor", "Below average", "Okay", "Good", "Excellent"];
  return (
    <fieldset>
      <legend className="sr-only">Rating</legend>
      <div className="flex items-center gap-1">
        {[1, 2, 3, 4, 5].map((star) => (
          <label key={star} className="pressable relative inline-flex size-11 cursor-pointer items-center justify-center rounded-full has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-ink">
            <input type="radio" name={name} value={star} checked={value === star} onChange={() => onChange(star)} className="sr-only" />
            <Star aria-hidden className={cn("size-8 transition-colors duration-150", star <= value ? "fill-orange stroke-orange-ink" : "fill-transparent stroke-line-strong")} strokeWidth={1.5} />
            <span className="sr-only">{`${star} star${star > 1 ? "s" : ""} — ${labels[star - 1]}`}</span>
          </label>
        ))}
        <span className="ml-2 text-sm font-semibold text-ink-2" aria-hidden>{value ? labels[value - 1] : "Tap a star"}</span>
      </div>
    </fieldset>
  );
}
