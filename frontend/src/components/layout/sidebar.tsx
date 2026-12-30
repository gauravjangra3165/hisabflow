"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Building2, LogOut, X } from "lucide-react";
import { useAuth } from "@/components/auth/auth-context";
import { BrandLogo } from "@/components/ui/brand-logo";
import { cn } from "@/lib/cn";
import { NAV_ITEMS } from "@/lib/navigation";

export interface SidebarProps {
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

export function Sidebar({ mobileOpen, onCloseMobile }: SidebarProps) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, activeBusiness, businesses, switchBusiness, logout } = useAuth();
  const [signingOut, setSigningOut] = useState(false);

  useEffect(() => {
    if (!mobileOpen) {
      return;
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onCloseMobile();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [mobileOpen, onCloseMobile]);

  const handleLogout = async () => {
    setSigningOut(true);
    try {
      await logout();
      onCloseMobile();
      router.replace("/login");
    } finally {
      setSigningOut(false);
    }
  };

  const handleSwitchBusiness = async (businessId: string) => {
    if (!businessId || businessId === activeBusiness?.id) {
      return;
    }
    await switchBusiness(businessId);
  };

  const renderBusinessSelector = () => {
    if (!activeBusiness) {
      return null;
    }
    return (
      <div className="border-b border-white/10 px-4 py-3">
        <label
          htmlFor="workspace-switcher"
          className="mb-1.5 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400"
        >
          <Building2 className="h-3 w-3" aria-hidden="true" />
          Active Business
        </label>
        {businesses.length > 1 ? (
          <select
            id="workspace-switcher"
            value={activeBusiness.id}
            onChange={(e) => void handleSwitchBusiness(e.target.value)}
            className="w-full rounded-lg border border-white/15 bg-navy-800 px-2.5 py-2 text-xs font-medium text-white focus:border-emerald-400 focus:outline-none"
          >
            {businesses.map((biz) => (
              <option key={biz.id} value={biz.id} className="bg-navy-900 text-white">
                {biz.name} ({biz.role})
              </option>
            ))}
          </select>
        ) : (
          <div className="rounded-lg border border-white/10 bg-navy-800/80 px-2.5 py-2">
            <p className="truncate text-xs font-semibold text-white">{activeBusiness.name}</p>
            <p className="mt-0.5 text-[10px] capitalize text-emerald-300">{activeBusiness.role}</p>
          </div>
        )}
      </div>
    );
  };

  const renderNavLinks = (closeOnSelect: boolean) => (
    <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4" aria-label="Primary Navigation">
      <p className="mb-2 px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400/80">
        Workspace
      </p>
      {NAV_ITEMS.map((item) => {
        const Icon = item.icon;
        const isActive =
          item.href === "/"
            ? pathname === "/"
            : pathname === item.href || pathname.startsWith(`${item.href}/`);

        return (
          <Link
            key={item.id}
            href={item.href}
            onClick={closeOnSelect ? onCloseMobile : undefined}
            aria-current={isActive ? "page" : undefined}
            className={cn(
              "group flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors",
              isActive
                ? "bg-white/12 text-white ring-1 ring-white/15"
                : "text-slate-300 hover:bg-white/5 hover:text-white"
            )}
          >
            <Icon
              className={cn(
                "h-4 w-4 shrink-0 transition-colors",
                isActive ? "text-emerald-400" : "text-slate-400 group-hover:text-slate-200"
              )}
              aria-hidden="true"
            />
            <span className="truncate">{item.label}</span>
          </Link>
        );
      })}
    </nav>
  );

  const footer = (
    <div className="border-t border-white/10 px-4 py-4">
      {user ? (
        <div className="flex items-center justify-between gap-2 rounded-xl bg-navy-800/80 p-3 ring-1 ring-white/10">
          <div className="min-w-0">
            <p className="truncate text-xs font-semibold text-white">{user.full_name}</p>
            <p className="truncate text-[11px] text-slate-400">{user.email}</p>
          </div>
          <button
            type="button"
            onClick={() => void handleLogout()}
            disabled={signingOut}
            aria-label="Sign out"
            title="Sign out"
            className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-slate-300 transition-colors hover:bg-white/10 hover:text-white disabled:opacity-50"
          >
            <LogOut className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      ) : null}
    </div>
  );

  return (
    <>
      <aside className="hidden bg-navy-900 lg:fixed lg:inset-y-0 lg:left-0 lg:z-30 lg:flex lg:w-64 lg:flex-col">
        <div className="flex h-16 items-center border-b border-white/10 px-5">
          <Link
            href="/"
            className="rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400"
          >
            <BrandLogo tone="light" />
          </Link>
        </div>
        {renderBusinessSelector()}
        {renderNavLinks(false)}
        {footer}
      </aside>

      {mobileOpen ? (
        <div
          className="fixed inset-0 z-50 flex lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Mobile Navigation"
        >
          <button
            type="button"
            className="fixed inset-0 bg-navy-950/60 backdrop-blur-[1px]"
            aria-label="Close navigation menu"
            onClick={onCloseMobile}
          />
          <aside className="relative z-10 flex w-72 max-w-[82vw] flex-col bg-navy-900 shadow-elevated">
            <div className="flex h-16 items-center justify-between border-b border-white/10 px-5">
              <Link href="/" onClick={onCloseMobile}>
                <BrandLogo tone="light" />
              </Link>
              <button
                type="button"
                onClick={onCloseMobile}
                className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-300 hover:bg-white/10 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400"
                aria-label="Close navigation menu"
              >
                <X className="h-5 w-5" aria-hidden="true" />
              </button>
            </div>
            {renderBusinessSelector()}
            {renderNavLinks(true)}
            {footer}
          </aside>
        </div>
      ) : null}
    </>
  );
}
