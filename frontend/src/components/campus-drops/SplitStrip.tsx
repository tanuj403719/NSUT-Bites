import { Tag } from "@/components/ui/Tag";
import { cn } from "@/utils/cn";

// A HYPOTHETICAL illustration of how one ₹60 delivery estimate splits as more baskets are confirmed.
// The numbers are fixed teaching examples, not this drop's quote and not calculated for billing.
const EXAMPLES = [
  { baskets: 1, each: "₹60" },
  { baskets: 2, each: "₹30 each" },
  { baskets: 3, each: "₹20 each" },
];

export function SplitStrip({ className }: { className?: string }) {
  return (
    <figure className={cn("flex flex-col gap-3", className)}>
      <figcaption className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="font-semibold">How a delivery estimate splits</span>
        <Tag tone="amber">Hypothetical illustration</Tag>
      </figcaption>
      <ul className="flex flex-col gap-2">
        {EXAMPLES.map((example) => (
          <li key={example.baskets} className="grid grid-cols-[5.5rem_minmax(0,1fr)_5rem] items-center gap-3 text-sm">
            <span className="text-ink-2">{example.baskets} {example.baskets === 1 ? "basket" : "baskets"}</span>
            <span className="flex h-6 gap-[3px]" aria-hidden>
              {Array.from({ length: example.baskets }, (_, index) => (
                <span key={index} className={cn("h-full flex-1 rounded-[5px]", index === 0 ? "bg-orange" : "bg-orange-tint")} />
              ))}
            </span>
            <span className="tabular text-right font-semibold">{example.each}</span>
          </li>
        ))}
      </ul>
      <p className="text-[0.8125rem] text-ink-2">The number of <strong className="text-ink">confirmed baskets</strong> decides each share. Your real estimate comes from NSUT Bites' backend and is not a Swiggy charge or a guaranteed saving.</p>
    </figure>
  );
}
