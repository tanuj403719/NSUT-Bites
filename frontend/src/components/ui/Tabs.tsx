import * as TabsPrimitive from "@radix-ui/react-tabs";
import type { ComponentProps } from "react";
import { cn } from "@/utils/cn";

export const Tabs = TabsPrimitive.Root;

// The tab row: a kraft track with the active tab raised in white (keyboard arrows move between tabs).
export function TabsList({ className, ...props }: ComponentProps<typeof TabsPrimitive.List>) {
  return <TabsPrimitive.List className={cn("inline-flex rounded-full bg-kraft p-1", className)} {...props} />;
}

// One tab button.
export function TabsTrigger({ className, ...props }: ComponentProps<typeof TabsPrimitive.Trigger>) {
  return (
    <TabsPrimitive.Trigger
      className={cn(
        "pressable inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-full px-4 text-sm font-semibold text-ink-2",
        "data-[state=active]:bg-surface data-[state=active]:text-ink data-[state=active]:shadow-[var(--shadow-card)]",
        className,
      )}
      {...props}
    />
  );
}

// The panel shown for the active tab.
export function TabsContent({ className, ...props }: ComponentProps<typeof TabsPrimitive.Content>) {
  return <TabsPrimitive.Content className={cn("mt-5 focus-visible:outline-offset-4", className)} {...props} />;
}
