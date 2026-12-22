import { ShieldAlert } from "lucide-react";
import type { ReactNode } from "react";
import { Link, Navigate, useLocation } from "react-router";
import { BrandMark } from "@/components/layout/BrandMark";
import { ErrorState } from "@/components/feedback/ErrorState";
import { Button } from "@/components/ui/Button";
import { Spinner } from "@/components/ui/Spinner";
import { useAuth } from "@/context/AuthContext";

// A calm full-screen placeholder while the session's profile loads.
function FullScreenLoading() {
  return (
    <div className="flex min-h-dvh flex-col items-center justify-center gap-4">
      <BrandMark />
      <Spinner className="size-5 text-ink-2" label="Loading your account" />
    </div>
  );
}

// Lets only signed-in users through; others go to /login and come back afterwards.
export function ProtectedRoute({ children }: { children: ReactNode }) {
  const { status, endReason, profileError, retryProfile, logout } = useAuth();
  const location = useLocation();
  if (status === "anonymous") {
    const next = `${location.pathname}${location.search}`;
    const params = new URLSearchParams();
    if (next !== "/") params.set("next", next);
    if (endReason === "expired") params.set("reason", "expired");
    const query = params.toString();
    return <Navigate to={`/login${query ? `?${query}` : ""}`} replace />;
  }
  if (status === "loading") {
    if (profileError) {
      return (
        <div className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-4 px-4">
          <BrandMark />
          <ErrorState error={profileError} onRetry={retryProfile} />
          <Button variant="ghost" onClick={logout}>Log out</Button>
        </div>
      );
    }
    return <FullScreenLoading />;
  }
  return <>{children}</>;
}

// Lets only operators and admins (as reported by the backend) see operator screens.
export function OperatorRoute({ children }: { children: ReactNode }) {
  const { isOperator } = useAuth();
  if (!isOperator) {
    return (
      <div className="mx-auto flex max-w-md flex-col items-start gap-3 py-10">
        <ShieldAlert className="size-8 text-orange-ink" aria-hidden />
        <h1 className="text-2xl font-bold">Operator access only</h1>
        <p className="text-ink-2">This dashboard is for campus operators. Your account is a student account, and roles can't be changed from the app.</p>
        <Button asChild variant="secondary"><Link to="/">Back to Home</Link></Button>
      </div>
    );
  }
  return <>{children}</>;
}

// Sends signed-in users away from the login and register pages.
export function GuestRoute({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  const location = useLocation();
  if (status === "authenticated") {
    const next = new URLSearchParams(location.search).get("next");
    return <Navigate to={next && next.startsWith("/") && !next.startsWith("//") ? next : "/"} replace />;
  }
  return <>{children}</>;
}
