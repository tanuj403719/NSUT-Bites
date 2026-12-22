import { forwardRef, useState } from "react";
import { cn } from "@/utils/cn";

export const OTP_LENGTH = 6;

interface OtpInputProps {
  id: string;
  value: string;
  onChange: (value: string) => void;
  /** Called once when the sixth digit arrives (typed, pasted or autofilled). */
  onComplete?: (value: string) => void;
  describedBy?: string;
  invalid?: boolean;
  disabled?: boolean;
  autoFocus?: boolean;
}

// A six-digit code field. It is ONE real input (so paste, phone autofill via autocomplete="one-time-code",
// screen readers and password managers all work), drawn as six boxes. Anything that is not a digit is dropped,
// so pasting "123 456" or "Code: 123456" still works. Paste is never blocked.
export const OtpInput = forwardRef<HTMLInputElement, OtpInputProps>(function OtpInput(
  { id, value, onChange, onComplete, describedBy, invalid, disabled, autoFocus },
  ref,
) {
  const [focused, setFocused] = useState(false);
  const active = Math.min(value.length, OTP_LENGTH - 1);

  // Keeps digits only (max six) and reports completion once the code is full.
  function handleChange(raw: string) {
    const digits = raw.replace(/\D/g, "").slice(0, OTP_LENGTH);
    onChange(digits);
    if (digits.length === OTP_LENGTH && digits !== value) onComplete?.(digits);
  }

  return (
    <div className="relative w-full max-w-sm">
      <input
        ref={ref}
        id={id}
        type="text"
        inputMode="numeric"
        autoComplete="one-time-code"
        pattern="[0-9]*"
        maxLength={OTP_LENGTH + 10 /* room for pasted spaces/dashes, cleaned in handleChange */}
        value={value}
        onChange={(event) => handleChange(event.target.value)}
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
        aria-describedby={describedBy}
        aria-invalid={invalid}
        disabled={disabled}
        autoFocus={autoFocus}
        spellCheck={false}
        className="absolute inset-0 z-10 size-full cursor-text appearance-none bg-transparent text-transparent caret-transparent opacity-0 disabled:cursor-not-allowed"
      />
      <div aria-hidden className="grid grid-cols-6 gap-2">
        {Array.from({ length: OTP_LENGTH }, (_, index) => {
          const digit = value[index] ?? "";
          const isActive = focused && !disabled && index === active;
          return (
            <div
              key={index}
              className={cn(
                "flex h-14 items-center justify-center rounded-[var(--radius-control)] border bg-surface text-2xl font-bold tabular-nums text-ink transition-[border-color,box-shadow] duration-150",
                invalid ? "border-red" : digit ? "border-ink" : "border-line-strong",
                isActive && "outline-2 outline-offset-2 outline-ink",
                disabled && "bg-kraft text-ink-2",
              )}
            >
              {digit || (isActive ? <span className="h-6 w-0.5 animate-pulse bg-ink motion-reduce:animate-none" /> : null)}
            </div>
          );
        })}
      </div>
    </div>
  );
});
