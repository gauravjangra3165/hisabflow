"use client";

import { usePathname } from "next/navigation";
import { Menu, RefreshCw } from "lucide-react";
import { useAuth } from "@/components/auth/auth-context";
import { useBackendHealth } from "@/components/health/health-context";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { getNavItemByPath } from "@/lib/navigation";

export interface TopbarProps {
  onOpenMobile: () => void;
}

export function Topbar({ onOpenMobile }: TopbarProps) {
  const pathname = usePathname();
  const current = getNavItemByPath(pathname);
  const { state, refresh, isRefreshing } = useBackendHealth();
  const { activeBusiness } = useAuth();

  let statusVariant: "positive" | "negative" | "warning" | "neutral" = "neutral";
  let statusText = "Checking API…";

  if (state.kind === "ready") {
    if (state.data.database.status === "connected") {
      statusVariant = "positive";
      statusText = "API & DB Connected";
    } else if (state.data.database.status === "not_configured") {
      statusVariant = "warning";
      statusText = "API Online · DB Unset";
    } else {
      statusVariant = "negative";
      statusText = "DB Unavailable";
    }
  } else if (state.kind === "offline") {
    statusVariant = "negative";
    statusText = "API Offline";
  }

  return (
    <header className="sticky top-0 z-20 flex h-16 shrink-0 items-center justify-between gap-3 border-b border-slate-200 bg-white/95 px-4 backdrop-blur sm:px-6 lg:px-8">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobile}
          className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-slate-200 text-navy-900 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-navy-500 lg:hidden"
          aria-label="Open navigation menu"
        >
          <Menu className="h-5 w-5" aria-hidden="true" />
        </button>
        <div className="min-w-0">
          <h1 className="truncate text-base font-semibold tracking-tight text-navy-900 sm:text-lg">
            {current.label}
          </h1>
          <p className="hidden truncate text-xs text-slate-500 sm:block">
            {current.description}
          </p>
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-2 sm:gap-3">
        {activeBusiness ? (
          <span className="hidden rounded-full border border-navy-100 bg-navy-50 px-2.5 py-1 text-xs font-medium capitalize text-navy-800 lg:inline-flex">
            {activeBusiness.currency_code} · {activeBusiness.role}
          </span>
        ) : (
          <span className="hidden rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-navy-900 md:inline-flex">
            INR (₹)
          </span>
        )}

        <Badge variant={statusVariant} className="whitespace-nowrap">
          <span
            className={`h-1.5 w-1.5 rounded-full ${
              statusVariant === "positive"
                ? "bg-positive"
                : statusVariant === "negative"
                ? "bg-negative"
                : statusVariant === "warning"
                ? "bg-amber-500"
                : "bg-slate-400"
            }`}
            aria-hidden="true"
          />
          <span className="hidden sm:inline">{statusText}</span>
          <span className="sm:hidden">
            {state.kind === "offline"
              ? "Offline"
              : state.kind === "ready"
              ? "API OK"
              : "..."}
          </span>
        </Badge>
        <Button
          variant="outline"
          size="sm"
          onClick={() => void refresh()}
          disabled={isRefreshing}
          aria-label="Check backend health status"
        >
          <RefreshCw
            className={`h-3.5 w-3.5 ${isRefreshing ? "animate-spin" : ""}`}
            aria-hidden="true"
          />
          <span className="hidden sm:inline">Check API</span>
        </Button>
      </div>
    </header>
  );
}
