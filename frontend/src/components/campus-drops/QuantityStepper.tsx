import { Minus, Plus } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { cn } from "@/utils/cn";

interface QuantityStepperProps {
  value: number;
  max: number;
  onChange: (value: number) => void;
  disabled?: boolean;
  label: string;
}

// − value + control. The number slides 2px when it changes so the change is noticed without layout shift.
export function QuantityStepper({ value, max, onChange, disabled, label }: QuantityStepperProps) {
  return (
    <div className={cn("inline-flex h-11 items-center rounded-full border border-line-strong bg-surface", disabled && "opacity-55")} role="group" aria-label={`Quantity of ${label}`}>
      <button type="button" className="pressable inline-flex size-11 cursor-pointer items-center justify-center rounded-full disabled:cursor-not-allowed" onClick={() => onChange(value - 1)} disabled={disabled || value <= 0} aria-label={`Remove one ${label}`}>
        <Minus className="size-4" aria-hidden />
      </button>
      <span className="relative inline-flex w-7 justify-center overflow-hidden" aria-live="polite">
        <AnimatePresence mode="popLayout" initial={false}>
          <motion.span key={value} className="tabular text-base font-bold" initial={{ y: 6, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: -6, opacity: 0 }} transition={{ duration: 0.14, ease: [0.23, 1, 0.32, 1] }}>
            {value}
          </motion.span>
        </AnimatePresence>
      </span>
      <button type="button" className="pressable inline-flex size-11 cursor-pointer items-center justify-center rounded-full disabled:cursor-not-allowed" onClick={() => onChange(value + 1)} disabled={disabled || value >= max} aria-label={`Add one ${label}`}>
        <Plus className="size-4" aria-hidden />
      </button>
    </div>
  );
}
