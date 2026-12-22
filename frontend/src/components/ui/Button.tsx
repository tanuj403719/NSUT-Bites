import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { forwardRef, type ButtonHTMLAttributes } from "react";
import { Spinner } from "@/components/ui/Spinner";
import { cn } from "@/utils/cn";

// Button styles (shadcn/ui pattern). Orange buttons always carry INK text: white on this orange fails contrast.
// eslint-disable-next-line react-refresh/only-export-components
export const buttonVariants = cva(
  "pressable inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-[var(--radius-control)] font-semibold select-none disabled:cursor-not-allowed disabled:opacity-55 cursor-pointer",
  {
    variants: {
      variant: {
        primary: "bg-orange text-ink [@media(hover:hover)]:hover:bg-orange-hover",
        secondary: "bg-surface text-ink border border-line-strong [@media(hover:hover)]:hover:bg-kraft",
        ghost: "bg-transparent text-ink [@media(hover:hover)]:hover:bg-kraft",
        dark: "bg-ink text-ground [@media(hover:hover)]:hover:bg-[#3a3129]",
        danger: "bg-surface text-red border border-red [@media(hover:hover)]:hover:bg-red-tint",
        dangerSolid: "bg-red text-white [@media(hover:hover)]:hover:bg-[#9a1d13]",
        link: "bg-transparent text-orange-ink underline underline-offset-4 decoration-1 px-0 h-auto [@media(hover:hover)]:hover:decoration-2",
      },
      size: {
        sm: "h-9 px-3 text-sm",
        md: "h-11 px-4 text-[0.9375rem]",
        lg: "h-13 px-6 text-base",
        icon: "size-11 p-0",
      },
    },
    defaultVariants: { variant: "primary", size: "md" },
  },
);

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonVariants> {
  asChild?: boolean;
  loading?: boolean;
  loadingText?: string;
}

// A button with press feedback and a loading state that keeps the label visible next to a spinner.
export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { className, variant, size, asChild = false, loading = false, loadingText, disabled, children, type, ...props },
  ref,
) {
  const Component = asChild ? Slot : "button";
  return (
    <Component
      ref={ref}
      type={asChild ? undefined : (type ?? "button")}
      className={cn(buttonVariants({ variant, size }), className)}
      disabled={asChild ? undefined : disabled || loading}
      aria-busy={loading || undefined}
      {...props}
    >
      {loading && !asChild ? (
        <>
          <Spinner />
          <span>{loadingText ?? children}</span>
        </>
      ) : (
        children
      )}
    </Component>
  );
});
