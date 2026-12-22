import { LoaderCircle } from "lucide-react";
import { cn } from "@/utils/cn";

// A small spinning loader. Decorative by default; give it a label when it is the only status shown.
export function Spinner({ className, label }: { className?: string; label?: string }) {
  return (
    <span role={label ? "status" : undefined} className="inline-flex items-center">
      <LoaderCircle aria-hidden className={cn("size-4 animate-spin [animation-duration:700ms]", className)} />
      {label ? <span className="sr-only">{label}</span> : null}
    </span>
  );
}
