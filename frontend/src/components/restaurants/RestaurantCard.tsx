import { Clock, MapPin, Star } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { Tag } from "@/components/ui/Tag";
import type { RestaurantResponse } from "@/types/api";

// A restaurant tile from live discovery. Uses Swiggy's own image when it sends one; otherwise initials.
export function ProviderImage({ src, name, className }: { src?: string | null; name: string; className?: string }) {
  const [broken, setBroken] = useState(false);
  const initials = name.split(/\s+/).filter(Boolean).slice(0, 2).map((word) => word[0]?.toUpperCase()).join("");
  return (
    <div className={`relative overflow-hidden bg-kraft ${className ?? ""}`}>
      {src && !broken ? (
        <img src={src} alt="" width={640} height={400} loading="lazy" decoding="async" referrerPolicy="no-referrer" onError={() => setBroken(true)} className="size-full object-cover" />
      ) : (
        <div className="flex size-full items-center justify-center"><span className="font-display text-3xl font-bold text-ink-3" aria-hidden>{initials}</span></div>
      )}
    </div>
  );
}

// Shows whatever Swiggy returned for a restaurant; missing optional values are simply left out.
export function RestaurantCard({ restaurant }: { restaurant: RestaurantResponse }) {
  const closed = restaurant.availability_status && !/open/i.test(restaurant.availability_status);
  const body = (
    <>
      <ProviderImage src={restaurant.image_url} name={restaurant.name} className="aspect-[16/10] w-full" />
      <div className="flex flex-1 flex-col gap-1.5 p-4">
        <div className="flex items-start justify-between gap-2">
          <h3 className="min-w-0 text-[1.125rem] font-semibold leading-tight">{restaurant.name}</h3>
          {restaurant.rating ? <span className="tabular inline-flex shrink-0 items-center gap-1 rounded-full bg-green-tint px-2 py-0.5 text-sm font-bold text-green"><Star className="size-3.5 fill-current" aria-hidden />{restaurant.rating.toFixed(1)}<span className="sr-only"> out of 5</span></span> : null}
        </div>
        {restaurant.cuisines?.length ? <p className="line-clamp-1 text-sm text-ink-2">{restaurant.cuisines.join(", ")}</p> : null}
        <div className="mt-auto flex flex-wrap items-center gap-x-3 gap-y-1 pt-1 text-[0.8125rem] text-ink-2">
          {restaurant.delivery_time_minutes ? <span className="inline-flex items-center gap-1"><Clock className="size-3.5" aria-hidden />{restaurant.delivery_time_minutes} min</span> : null}
          {restaurant.area_name ? <span className="inline-flex min-w-0 items-center gap-1"><MapPin className="size-3.5 shrink-0" aria-hidden /><span className="truncate">{restaurant.area_name}</span></span> : null}
          {restaurant.availability_status ? <Tag tone={closed ? "neutral" : "green"}>{restaurant.availability_status}</Tag> : null}
        </div>
      </div>
    </>
  );
  const className = "pressable flex h-full flex-col overflow-hidden rounded-[var(--radius-card)] bg-surface shadow-[var(--shadow-card)]";
  return restaurant.restaurant_id ? (
    <Link to={`/restaurants/${encodeURIComponent(restaurant.restaurant_id)}`} className={className}>{body}</Link>
  ) : (
    <div className={className}>{body}</div>
  );
}
