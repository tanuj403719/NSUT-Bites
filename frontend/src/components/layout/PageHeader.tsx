import { ArrowLeft } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";
import { cn } from "@/utils/cn";

// The top of a page: optional back link, one h1, a short line of context and page actions.
export function PageHeader({ title, description, actions, backTo, backLabel, className }: { title: ReactNode; description?: ReactNode; actions?: ReactNode; backTo?: string; backLabel?: string; className?: string }) {
  return (
    <div className={cn("mb-6 flex flex-col gap-3 md:mb-8", className)}>
      {backTo ? (
        <Link to={backTo} className="inline-flex w-fit items-center gap-1 rounded-md py-1 text-sm font-semibold text-ink-2 [@media(hover:hover)]:hover:text-ink">
          <ArrowLeft className="size-4" aria-hidden /> {backLabel ?? "Back"}
        </Link>
      ) : null}
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0 max-w-2xl">
          <h1 className="text-[1.75rem] font-bold leading-[1.1] md:text-[2rem]">{title}</h1>
          {description ? <p className="mt-1.5 text-[0.9375rem] text-ink-2">{description}</p> : null}
        </div>
        {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
      </div>
    </div>
  );
}
