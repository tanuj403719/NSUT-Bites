import { Plus } from "lucide-react";
import { useState } from "react";
import { QuantityStepper } from "@/components/campus-drops/QuantityStepper";
import { IllustrativeTag, SimulatedPriceTag } from "@/components/swiggy/SourceTag";
import { Button } from "@/components/ui/Button";
import { VegMark } from "@/components/ui/VegMark";
import { LIMITS, type DropMenuItem } from "@/types/api";
import { illustrativePhotoFor } from "@/utils/foodImages";
import { formatPaise } from "@/utils/money";
import { cn } from "@/utils/cn";

// A typographic tile used when there is no suitable illustrative photo (never a random stock image).
function DishTile({ name }: { name: string }) {
  const initials = name.split(/\s+/).filter(Boolean).slice(0, 2).map((word) => word[0]?.toUpperCase()).join("");
  return (
    <div className="flex size-full items-center justify-center bg-kraft">
      <span className="font-display text-4xl font-bold text-ink-3" aria-hidden>{initials}</span>
    </div>
  );
}

// One dish on a drop's SIMULATED menu, with its known per-unit price in paise and quantity controls.
// Once baskets can no longer be edited, the controls are replaced by a read-only "×N in your basket".
export function MenuDishCard({ item, quantity, onChange, editable }: { item: DropMenuItem; quantity: number; onChange: (quantity: number) => void; editable: boolean }) {
  const photo = illustrativePhotoFor(item.name);
  const [broken, setBroken] = useState(false);
  return (
    <article className={cn("flex h-full flex-col overflow-hidden rounded-[var(--radius-card)] bg-surface shadow-[var(--shadow-card)]", !item.is_available && "opacity-70")}>
      <div className="relative aspect-[4/3] w-full bg-kraft">
        {photo && !broken ? (
          <>
            <img src={photo.src} alt={photo.alt} width={960} height={720} loading="lazy" decoding="async" onError={() => setBroken(true)} className="size-full object-cover" />
            <IllustrativeTag className="absolute left-2.5 top-2.5" />
          </>
        ) : (
          <DishTile name={item.name} />
        )}
      </div>
      <div className="flex flex-1 flex-col gap-2 p-4">
        <div className="flex items-start justify-between gap-3">
          <h3 className="min-w-0 text-[1.125rem] font-semibold leading-tight">{item.name}</h3>
          <VegMark isVeg={item.is_veg} className="mt-0.5" />
        </div>
        {item.description ? <p className="line-clamp-2 text-sm text-ink-2">{item.description}</p> : null}
        <div className="mt-auto flex flex-wrap items-center gap-2 pt-2">
          <span className="tabular text-xl font-bold">{formatPaise(item.price_paise)}</span>
          <SimulatedPriceTag demo={item.data_source === "demo"} />
        </div>
        <div className="pt-2">
          {!editable ? (
            quantity > 0 ? <p className="tabular text-sm font-semibold text-ink-2">×{quantity} in your basket</p> : null
          ) : !item.is_available ? (
            <p className="text-sm font-semibold text-ink-2">Unavailable right now</p>
          ) : quantity > 0 ? (
            <QuantityStepper value={quantity} max={LIMITS.basketQuantityMax} onChange={onChange} disabled={!editable} label={item.name} />
          ) : (
            <Button variant="secondary" onClick={() => onChange(1)} disabled={!editable} className="w-full sm:w-auto"><Plus className="size-4" aria-hidden /> Add to basket</Button>
          )}
        </div>
      </div>
    </article>
  );
}
