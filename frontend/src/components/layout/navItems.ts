import { Compass, House, LayoutDashboard, Stamp, Ticket, User, type LucideIcon } from "lucide-react";

export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  end?: boolean;
}

// The five primary student destinations (bottom bar on phones, header on larger screens).
export const PRIMARY_NAV: NavItem[] = [
  { to: "/", label: "Home", icon: House, end: true },
  { to: "/finds", label: "Campus Finds", icon: Stamp },
  { to: "/drops", label: "Campus Drops", icon: Ticket },
  { to: "/activity", label: "My Activity", icon: Compass },
  { to: "/profile", label: "Profile", icon: User },
];

// Shown only when the backend says the user is an operator or admin.
export const OPERATOR_NAV: NavItem = { to: "/operator", label: "Operator", icon: LayoutDashboard };
