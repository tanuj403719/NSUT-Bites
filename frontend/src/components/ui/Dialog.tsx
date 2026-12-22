import * as DialogPrimitive from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/utils/cn";

interface DialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: ReactNode;
  description?: ReactNode;
  children: ReactNode;
  className?: string;
}

// An accessible dialog (Radix): focus is trapped, Esc closes it, and focus returns to the trigger.
export function Dialog({ open, onOpenChange, title, description, children, className }: DialogProps) {
  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="dialog-overlay fixed inset-0 z-50 bg-ink/45" />
        <DialogPrimitive.Content
          className={cn(
            "dialog-content fixed left-1/2 top-1/2 z-50 flex max-h-[min(90dvh,720px)] w-[calc(100%-2rem)] max-w-lg -translate-x-1/2 -translate-y-1/2 flex-col overflow-hidden rounded-[var(--radius-card)] bg-ground shadow-[var(--shadow-pop)]",
            className,
          )}
        >
          <div className="flex items-start justify-between gap-4 border-b border-line px-5 pb-3 pt-5">
            <div className="min-w-0">
              <DialogPrimitive.Title className="font-display text-xl font-bold leading-tight">{title}</DialogPrimitive.Title>
              {description ? <DialogPrimitive.Description className="mt-1 text-sm text-ink-2">{description}</DialogPrimitive.Description> : null}
            </div>
            <DialogPrimitive.Close className="pressable -mr-2 -mt-1 inline-flex size-11 shrink-0 cursor-pointer items-center justify-center rounded-full text-ink-2 [@media(hover:hover)]:hover:bg-kraft" aria-label="Close">
              <X className="size-5" aria-hidden />
            </DialogPrimitive.Close>
          </div>
          <div className="overflow-y-auto overscroll-contain px-5 py-4">{children}</div>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
