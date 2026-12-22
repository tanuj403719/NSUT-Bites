import { MapPin } from "lucide-react";
import { Link, NavLink, Outlet, ScrollRestoration } from "react-router";
import { BrandMark } from "@/components/layout/BrandMark";
import { OPERATOR_NAV, PRIMARY_NAV } from "@/components/layout/navItems";
import { SwiggyStatusChip } from "@/components/swiggy/SwiggyStatusChip";
import { env } from "@/config/env";
import { useAuth } from "@/context/AuthContext";
import { cn } from "@/utils/cn";

// The signed-in layout: sticky header (desktop), compact top bar + bottom tab bar (phones), and the page.
export function AppShell() {
  const { isOperator } = useAuth();
  const desktopNav = isOperator ? [...PRIMARY_NAV, OPERATOR_NAV] : PRIMARY_NAV;
  return (
    <div className="flex min-h-dvh flex-col">
      <a href="#main" className="sr-only z-[60] rounded-md bg-ink px-4 py-2 text-ground focus:not-sr-only focus:fixed focus:left-3 focus:top-3">
        Skip to content
      </a>

      <header className="sticky top-0 z-40 border-b border-line bg-ground/95 backdrop-blur-[2px] supports-[backdrop-filter]:bg-ground/90">
        <div className="mx-auto flex h-14 max-w-6xl items-center gap-3 px-4 md:px-6 lg:h-16">
          <Link to="/" className="rounded-lg" aria-label="NSUT Bites home">
            <BrandMark />
          </Link>
          <span className="hidden items-center gap-1 rounded-full bg-kraft px-2.5 py-1 text-xs font-semibold text-ink-2 xl:inline-flex">
            <MapPin className="size-3.5" aria-hidden /> {env.campusLabel}
          </span>
          <nav aria-label="Main" className="ml-auto hidden items-center gap-1 lg:flex">
            {desktopNav.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  cn(
                    "pressable rounded-full px-3 py-2 text-sm font-semibold text-ink-2 [@media(hover:hover)]:hover:bg-kraft [@media(hover:hover)]:hover:text-ink",
                    isActive && "bg-ink text-ground [@media(hover:hover)]:hover:bg-ink [@media(hover:hover)]:hover:text-ground",
                  )
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-2 lg:ml-3">
            <SwiggyStatusChip className="max-lg:h-8 max-lg:px-2.5 max-lg:text-xs" />
            {isOperator ? (
              <NavLink to="/operator" className="pressable inline-flex h-8 items-center rounded-full bg-ink px-3 text-xs font-semibold text-ground lg:hidden">
                Operator
              </NavLink>
            ) : null}
          </div>
        </div>
      </header>

      <main id="main" tabIndex={-1} className="mx-auto w-full max-w-6xl flex-1 px-4 pb-[calc(5.5rem+env(safe-area-inset-bottom))] pt-5 outline-none md:px-6 md:pt-8 lg:pb-16">
        <Outlet />
      </main>

      <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-40 border-t border-line bg-ground pb-[env(safe-area-inset-bottom)] lg:hidden">
        <ul className="mx-auto grid h-16 max-w-lg grid-cols-5">
          {PRIMARY_NAV.map((item) => (
            <li key={item.to} className="flex">
              <NavLink
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  cn("pressable flex flex-1 flex-col items-center justify-center gap-0.5 text-[0.6875rem] font-semibold leading-tight", isActive ? "text-ink" : "text-ink-2")
                }
              >
                {({ isActive }) => (
                  <>
                    <span className={cn("flex h-7 w-12 items-center justify-center rounded-full transition-colors duration-150", isActive && "bg-orange")}>
                      <item.icon className="size-5" aria-hidden strokeWidth={isActive ? 2.4 : 2} />
                    </span>
                    <span className="max-w-full truncate px-0.5">{item.label.replace("Campus ", "")}</span>
                  </>
                )}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <ScrollRestoration />
    </div>
  );
}
