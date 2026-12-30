"use client";

import Link from "next/link";
import {
  ArrowLeftRight,
  ArrowRight,
  FileBarChart2,
  FileText,
  IndianRupee,
  Receipt,
  Sparkles,
} from "lucide-react";
import { useAuth } from "@/components/auth/auth-context";
import { SystemStatusCard } from "@/components/health/system-status-card";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { NAV_ITEMS } from "@/lib/navigation";

const EMPTY_METRICS = [
  {
    id: "invoiced",
    label: "Total Invoiced (INR)",
    helper: "No invoices recorded yet",
    icon: FileText,
    tone: "navy" as const,
  },
  {
    id: "received",
    label: "Payments Received (INR)",
    helper: "No payments recorded yet",
    icon: IndianRupee,
    tone: "positive" as const,
  },
  {
    id: "expenses",
    label: "Total Expenses (INR)",
    helper: "No expenses recorded yet",
    icon: Receipt,
    tone: "negative" as const,
  },
  {
    id: "gst",
    label: "Net GST Position (INR)",
    helper: "No GST records yet",
    icon: FileBarChart2,
    tone: "navy" as const,
  },
];

const MODULE_CARDS = NAV_ITEMS.filter((item) => item.href !== "/");

export default function DashboardPage() {
  const { user, activeBusiness } = useAuth();

  return (
    <div className="space-y-6">
      <section className="rounded-2xl bg-navy-900 p-6 text-white shadow-card sm:p-8">
        <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
          <div className="max-w-2xl">
            <Badge
              variant="navy"
              className="mb-3 border-white/15 bg-white/10 text-emerald-300"
            >
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              Checkpoint 2 · Auth &amp; Multi-Tenant Database
            </Badge>
            <h2 className="text-2xl font-bold tracking-tight sm:text-3xl">
              Welcome{user ? `, ${user.full_name.split(" ")[0]}` : " to HisabFlow"}
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-slate-300">
              {activeBusiness ? (
                <>
                  Active workspace: <strong className="text-white">{activeBusiness.name}</strong>{" "}
                  ({activeBusiness.role}). Your financial records are strictly isolated per
                  business and will populate here once invoice, payment, and bookkeeping modules
                  are added.
                </>
              ) : (
                "No financial transactions have been recorded yet—metrics below will populate automatically once database-backed modules are added."
              )}
            </p>
          </div>
          <div className="flex shrink-0 flex-wrap gap-2.5">
            <Link
              href="/settings"
              className="inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-white px-4 text-sm font-semibold text-navy-900 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400"
            >
              Profile &amp; Settings
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </div>
        </div>
      </section>

      <section aria-label="Financial Summary Placeholders">
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {EMPTY_METRICS.map((metric) => {
            const Icon = metric.icon;
            const iconBg =
              metric.tone === "positive"
                ? "bg-positive-soft text-positive border-positive-border"
                : metric.tone === "negative"
                ? "bg-negative-soft text-negative border-negative-border"
                : "bg-navy-50 text-navy-800 border-navy-100";

            return (
              <Card key={metric.id}>
                <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                  <CardTitle className="text-xs font-medium text-slate-600">
                    {metric.label}
                  </CardTitle>
                  <div
                    className={`flex h-8 w-8 items-center justify-center rounded-lg border ${iconBg}`}
                  >
                    <Icon className="h-4 w-4" aria-hidden="true" />
                  </div>
                </CardHeader>
                <CardContent>
                  <p className="text-2xl font-bold tracking-tight text-slate-300">—</p>
                  <p className="mt-1 text-xs text-slate-500">{metric.helper}</p>
                </CardContent>
              </Card>
            );
          })}
        </div>
      </section>

      <section aria-label="Backend Connectivity">
        <SystemStatusCard />
      </section>

      <section className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between gap-2">
              <CardTitle>Cash Flow Overview</CardTitle>
              <Badge variant="neutral">Empty state</Badge>
            </div>
            <CardDescription>
              Inflows and outflows in INR (₹) will appear here once transactions are persisted.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="flex h-44 flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-surface-canvas px-6 text-center">
              <ArrowLeftRight className="mb-2 h-6 w-6 text-slate-400" aria-hidden="true" />
              <p className="text-sm font-medium text-navy-900">No cash-flow activity yet</p>
              <p className="mt-1 text-xs text-slate-500">
                Real-time charts will connect to persisted transaction data in upcoming checkpoints.
              </p>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center justify-between gap-2">
              <CardTitle>Recent Activity</CardTitle>
              <Badge variant="neutral">Empty state</Badge>
            </div>
            <CardDescription>
              Latest invoices, payments, expenses, and journal entries.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="flex h-44 flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-surface-canvas px-6 text-center">
              <FileText className="mb-2 h-6 w-6 text-slate-400" aria-hidden="true" />
              <p className="text-sm font-medium text-navy-900">No transactions recorded</p>
              <p className="mt-1 text-xs text-slate-500">
                No mock or sample entries are displayed. Your ledger starts clean.
              </p>
            </div>
          </CardContent>
        </Card>
      </section>

      <section aria-label="Workspace Modules">
        <div className="mb-3 flex items-center justify-between">
          <h3 className="text-sm font-semibold text-navy-900">Workspace Modules</h3>
          <span className="text-xs text-slate-500">{MODULE_CARDS.length} sections configured</span>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {MODULE_CARDS.map((item) => {
            const Icon = item.icon;
            return (
              <Link
                key={item.id}
                href={item.href}
                className="group rounded-2xl border border-slate-200/80 bg-white p-4 shadow-card transition-all hover:border-navy-300 hover:shadow-elevated focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-navy-500"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-navy-100 bg-navy-50 text-navy-800 transition-colors group-hover:bg-navy-900 group-hover:text-white">
                    <Icon className="h-4 w-4" aria-hidden="true" />
                  </div>
                  <ArrowRight
                    className="h-4 w-4 text-slate-300 transition-transform group-hover:translate-x-0.5 group-hover:text-navy-700"
                    aria-hidden="true"
                  />
                </div>
                <p className="mt-3 text-sm font-semibold text-navy-900">{item.label}</p>
                <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-slate-500">
                  {item.description}
                </p>
              </Link>
            );
          })}
        </div>
      </section>
    </div>
  );
}
