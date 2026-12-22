import type { ReactNode } from "react";
import { BrandMark } from "@/components/layout/BrandMark";
import { IllustrativeTag } from "@/components/swiggy/SourceTag";
import thaliPhoto from "@/assets/food/thali.webp";

// The login/register frame: an orange brand panel with a food photo (desktop) or a compact band (phones).
export function AuthLayout({ title, subtitle, children, footer }: { title: string; subtitle: ReactNode; children: ReactNode; footer: ReactNode }) {
  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)]">
      <aside className="relative flex flex-col justify-between gap-6 overflow-hidden bg-orange px-5 pb-6 pt-6 text-ink lg:min-h-dvh lg:px-12 lg:py-12">
        <BrandMark />
        <div className="hidden lg:block">
          <p className="max-w-md font-display text-[3rem] font-bold leading-[1.02] tracking-tight">Good food. Student prices. Campus convenience.</p>
          <ul className="mt-6 max-w-md space-y-2 text-[1.0625rem] font-medium">
            <li>Campus Finds: dishes classmates re-ordered, stamped with real receipts.</li>
            <li>Campus Drops: pick a pickup slot, choose your own food, share the delivery estimate.</li>
          </ul>
        </div>
        <p className="font-display text-2xl font-bold leading-tight lg:hidden">Good food. Student prices. Campus convenience.</p>
        <figure className="relative hidden aspect-[4/3] w-full max-w-lg overflow-hidden rounded-[var(--radius-card)] bg-kraft lg:block">
          <img src={thaliPhoto} alt="A vegetarian thali on a steel plate" width={960} height={720} fetchPriority="high" className="size-full object-cover" />
          <IllustrativeTag className="absolute left-3 top-3" />
        </figure>
      </aside>
      <section className="flex items-start justify-center px-5 py-8 sm:py-12 lg:items-center lg:px-12">
        <div className="w-full max-w-md">
          <h1 className="text-[2rem] font-bold leading-tight">{title}</h1>
          <p className="mt-1.5 text-ink-2">{subtitle}</p>
          <div className="mt-7">{children}</div>
          <div className="mt-6 text-[0.9375rem] text-ink-2">{footer}</div>
        </div>
      </section>
    </div>
  );
}
