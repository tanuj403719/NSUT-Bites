import { Star } from "lucide-react";
import { ProviderImage } from "@/components/restaurants/RestaurantCard";
import { Tag } from "@/components/ui/Tag";
import { VegMark } from "@/components/ui/VegMark";
import type { ProviderMenuItem } from "@/types/api";
import { formatProviderValue } from "@/utils/money";

// One live Swiggy dish. The price is shown exactly as Swiggy lists it (its unit is not confirmed).
export function DishRow({ item, showRestaurant = false }: { item: ProviderMenuItem; showRestaurant?: boolean }) {
  return (
    <div className="flex gap-4 py-4">
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <VegMark isVeg={item.is_veg} />
          {item.is_bestseller ? <Tag tone="orange">Bestseller</Tag> : null}
          {item.in_stock === false ? <Tag tone="neutral">Out of stock</Tag> : null}
        </div>
        <h3 className="mt-1 text-base font-semibold leading-snug">{item.name}</h3>
        {showRestaurant && item.restaurant_name ? <p className="text-sm text-ink-2">{item.restaurant_name}</p> : null}
        <div className="mt-1 flex flex-wrap items-center gap-x-3 text-sm">
          {item.price !== null && item.price !== undefined ? <span><span className="tabular font-semibold">{formatProviderValue(item.price)}</span> <span className="text-[0.8125rem] text-ink-3">as listed</span></span> : null}
          {item.rating ? <span className="inline-flex items-center gap-1 text-ink-2"><Star className="size-3.5 fill-orange stroke-orange-ink" aria-hidden />{item.rating}</span> : null}
        </div>
        {item.description ? <p className="mt-1 line-clamp-2 text-sm text-ink-2">{item.description}</p> : null}
      </div>
      {item.image_url ? <ProviderImage src={item.image_url} name={item.name} className="size-24 shrink-0 rounded-[var(--radius-control)]" /> : null}
    </div>
  );
}
