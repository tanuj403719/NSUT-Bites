import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MotionConfig } from "motion/react";
import { useSyncExternalStore } from "react";
import { RouterProvider } from "react-router";
import { Toaster } from "sonner";
import { shouldRetry } from "@/config/queryRetry";
import { AuthProvider } from "@/context/AuthContext";
import { router } from "@/router";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 30_000, retry: shouldRetry, refetchOnWindowFocus: false },
    mutations: { retry: false },
  },
});

const desktopQuery = "(min-width: 768px)";

// True on tablet/desktop widths (updates when the window is resized).
function useIsDesktop(): boolean {
  return useSyncExternalStore(
    (onChange) => {
      const list = window.matchMedia(desktopQuery);
      list.addEventListener("change", onChange);
      return () => list.removeEventListener("change", onChange);
    },
    () => window.matchMedia(desktopQuery).matches,
    () => false,
  );
}

// The app root: server-state cache, session, motion preferences, toasts and routes.
// Toasts sit top-right on larger screens (away from the header links) and top-centre on phones
// (clear of the bottom tab bar).
export function App() {
  const isDesktop = useIsDesktop();
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <MotionConfig reducedMotion="user">
          <RouterProvider router={router} />
          <Toaster
            position={isDesktop ? "top-right" : "top-center"}
            closeButton
            toastOptions={{ classNames: { toast: "!rounded-[var(--radius-card)] !border-line !bg-surface !text-ink !font-sans !shadow-[var(--shadow-pop)]", description: "!text-ink-2" } }}
          />
        </MotionConfig>
      </AuthProvider>
    </QueryClientProvider>
  );
}
