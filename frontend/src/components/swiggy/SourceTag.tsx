import { FlaskConical, Image as ImageIcon, Radio } from "lucide-react";
import { Tag } from "@/components/ui/Tag";
import type { DataSource } from "@/types/api";

// Says where discovery data came from: live Swiggy, or the backend's mock mode (never mixed silently).
export function SourceTag({ source }: { source: DataSource }) {
  return source === "swiggy_live" ? (
    <Tag tone="green" icon={<Radio className="size-3.5" aria-hidden />}>Live from Swiggy</Tag>
  ) : (
    <Tag tone="amber" icon={<FlaskConical className="size-3.5" aria-hidden />}>Mock data</Tag>
  );
}

// Marks a price set inside NSUT Bites for the simulation (never a verified Swiggy price).
export function SimulatedPriceTag({ demo }: { demo: boolean }) {
  return <Tag tone="ink">{demo ? "Demo dish · simulated price" : "Simulated price"}</Tag>;
}

// Marks stock food photography that only illustrates a dish.
export function IllustrativeTag({ className }: { className?: string }) {
  return (
    <span className={className}>
      <Tag tone="ink" className="bg-surface/90" icon={<ImageIcon className="size-3.5" aria-hidden />}>Illustrative photo</Tag>
    </span>
  );
}
