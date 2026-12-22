import { ChevronRight, LayoutDashboard, Link2, LogOut, Receipt, Store } from "lucide-react";
import { Link } from "react-router";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/Button";
import { Tag } from "@/components/ui/Tag";
import { env } from "@/config/env";
import { useAuth } from "@/context/AuthContext";
import { formatDayTime } from "@/utils/time";
import credits from "@/assets/food/credits.json";

// The student's account, shortcuts, logout, and the credits for the illustrative food photos.
export function ProfilePage() {
  const { user, isOperator, logout } = useAuth();
  if (!user) return null;
  const shortcuts = [
    { to: "/swiggy", label: "Swiggy connection", icon: Link2 },
    { to: "/orders", label: "Previous orders", icon: Receipt },
    { to: "/restaurants", label: "Restaurants & dishes", icon: Store },
    ...(isOperator ? [{ to: "/operator", label: "Operator dashboard", icon: LayoutDashboard }] : []),
  ];
  return (
    <div className="max-w-2xl">
      <PageHeader title={user.full_name} description={user.email} />
      <section aria-label="Account" className="rounded-[var(--radius-card)] bg-surface p-5 shadow-[var(--shadow-card)]">
        <dl className="grid gap-3 text-[0.9375rem] sm:grid-cols-2">
          <div><dt className="text-[0.8125rem] text-ink-3">Campus</dt><dd className="font-semibold">{env.campusLabel} <Tag tone="amber" className="ml-1">Not verified</Tag></dd></div>
          <div><dt className="text-[0.8125rem] text-ink-3">Account type</dt><dd className="font-semibold capitalize">{user.role}</dd></div>
          <div>
            <dt className="text-[0.8125rem] text-ink-3">E-mail</dt>
            <dd className="font-semibold">
              {user.is_email_verified ? <Tag tone="green">Verified</Tag> : <Tag tone="amber">Not verified</Tag>}
              {/* Only accounts created before email codes existed can be unverified; nothing verifies them silently. */}
              {!user.is_email_verified ? <span className="mt-1 block text-[0.8125rem] font-normal text-ink-2">This account was created before email verification.</span> : null}
            </dd>
          </div>
          <div><dt className="text-[0.8125rem] text-ink-3">Member since</dt><dd className="font-semibold">{formatDayTime(user.created_at)}</dd></div>
        </dl>
      </section>

      <nav aria-label="Shortcuts" className="mt-6 overflow-hidden rounded-[var(--radius-card)] bg-surface shadow-[var(--shadow-card)]">
        <ul className="divide-y divide-line">
          {shortcuts.map((item) => (
            <li key={item.to}>
              <Link to={item.to} className="flex items-center gap-3 px-5 py-4 font-semibold [@media(hover:hover)]:hover:bg-kraft">
                <item.icon className="size-5 text-orange-ink" aria-hidden />
                <span className="flex-1">{item.label}</span>
                <ChevronRight className="size-5 text-ink-3" aria-hidden />
              </Link>
            </li>
          ))}
        </ul>
      </nav>

      <Button variant="secondary" className="mt-6 w-full sm:w-auto" onClick={logout}><LogOut className="size-4" aria-hidden /> Log out</Button>

      <details className="mt-10 rounded-[var(--radius-card)] bg-kraft p-5">
        <summary className="cursor-pointer font-semibold">Image credits</summary>
        <p className="mt-2 text-sm text-ink-2">Food photos in NSUT Bites are illustrative and come from Wikimedia Commons. They are not photos of any restaurant's actual dishes.</p>
        <ul className="mt-3 space-y-2 text-sm">
          {credits.map((credit) => (
            <li key={credit.file}>
              <span className="font-semibold">{credit.subject}</span> — “{credit.title}” by {credit.author},{" "}
              {credit.license_url ? <a className="underline underline-offset-2" href={credit.license_url} target="_blank" rel="noopener noreferrer">{credit.license}</a> : credit.license}
              {" "}(<a className="underline underline-offset-2" href={credit.source} target="_blank" rel="noopener noreferrer">source</a>). {credit.changes}
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}
