import type { LucideIcon } from "lucide-react";
import {
  ArrowLeftRight,
  BookOpen,
  CreditCard,
  FileBarChart2,
  FileText,
  LayoutDashboard,
  Receipt,
  Settings,
  Users,
} from "lucide-react";

export interface NavItem {
  id: string;
  label: string;
  href: string;
  description: string;
  icon: LucideIcon;
  phaseNote: string;
}

export const NAV_ITEMS: NavItem[] = [
  {
    id: "dashboard",
    label: "Dashboard",
    href: "/",
    description: "Workspace overview and live backend connectivity.",
    icon: LayoutDashboard,
    phaseNote: "Foundation ready",
  },
  {
    id: "invoices",
    label: "Invoices",
    href: "/invoices",
    description: "Create, send, and automate GST-compliant INR invoices.",
    icon: FileText,
    phaseNote: "Upcoming checkpoint",
  },
  {
    id: "customers",
    label: "Customers",
    href: "/customers",
    description: "Manage client profiles, billing addresses, and GSTIN details.",
    icon: Users,
    phaseNote: "Upcoming checkpoint",
  },
  {
    id: "expenses",
    label: "Expenses",
    href: "/expenses",
    description: "Track vendor bills, categories, and input tax credits.",
    icon: Receipt,
    phaseNote: "Upcoming checkpoint",
  },
  {
    id: "payments",
    label: "Payments",
    href: "/payments",
    description: "Record incoming and outgoing UPI, bank, and card payments.",
    icon: CreditCard,
    phaseNote: "Upcoming checkpoint",
  },
  {
    id: "cash-flow",
    label: "Cash Flow",
    href: "/cash-flow",
    description: "Monitor real-time inflows, outflows, and cash runway.",
    icon: ArrowLeftRight,
    phaseNote: "Upcoming checkpoint",
  },
  {
    id: "bookkeeping",
    label: "Bookkeeping",
    href: "/bookkeeping",
    description: "Double-entry ledger, chart of accounts, and journal entries.",
    icon: BookOpen,
    phaseNote: "Upcoming checkpoint",
  },
  {
    id: "gst-reports",
    label: "GST Reports",
    href: "/gst-reports",
    description: "GST tax summaries, outward supplies, and reconciliation.",
    icon: FileBarChart2,
    phaseNote: "Upcoming checkpoint",
  },
  {
    id: "settings",
    label: "Settings",
    href: "/settings",
    description: "Environment diagnostics, API connectivity, and future preferences.",
    icon: Settings,
    phaseNote: "Diagnostics live",
  },
];

export function getNavItemByPath(pathname: string): NavItem {
  if (pathname === "/") {
    return NAV_ITEMS[0];
  }
  const match = NAV_ITEMS.find(
    (item) => item.href !== "/" && (pathname === item.href || pathname.startsWith(`${item.href}/`))
  );
  return match ?? NAV_ITEMS[0];
}
