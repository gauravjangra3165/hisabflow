"use client";

import { useEffect, useState, type ReactNode } from "react";
import { usePathname, useRouter } from "next/navigation";
import { AuthProvider, useAuth } from "@/components/auth/auth-context";
import { HealthProvider } from "@/components/health/health-context";
import { Sidebar } from "@/components/layout/sidebar";
import { Topbar } from "@/components/layout/topbar";
import { BrandLogo } from "@/components/ui/brand-logo";

const PUBLIC_PATHS = new Set(["/login", "/register", "/forgot-password", "/reset-password"]);

function ShellContent({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, isLoading } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);

  const isPublicRoute = PUBLIC_PATHS.has(pathname);

  useEffect(() => {
    if (!isLoading && !isPublicRoute && !user) {
      router.replace("/login");
    }
  }, [isLoading, isPublicRoute, user, router]);

  if (isPublicRoute) {
    return <>{children}</>;
  }

  if (isLoading || !user) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-4 bg-navy-900 text-white">
        <BrandLogo tone="light" />
        <p className="text-sm text-slate-300">
          {isLoading ? "Verifying session…" : "Redirecting to sign in…"}
        </p>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen bg-surface-canvas">
      <Sidebar mobileOpen={mobileOpen} onCloseMobile={() => setMobileOpen(false)} />
      <div className="flex min-w-0 flex-1 flex-col lg:pl-64">
        <Topbar onOpenMobile={() => setMobileOpen(true)} />
        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          {children}
        </main>
      </div>
    </div>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <HealthProvider>
      <AuthProvider>
        <ShellContent>{children}</ShellContent>
      </AuthProvider>
    </HealthProvider>
  );
}
