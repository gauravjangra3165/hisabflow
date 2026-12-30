import type { ReactNode } from "react";
import Link from "next/link";
import { ShieldCheck, Lock, Building2 } from "lucide-react";
import { BrandLogo } from "@/components/ui/brand-logo";

export interface AuthShellProps {
  title: string;
  subtitle: string;
  children: ReactNode;
  footer?: ReactNode;
}

export function AuthShell({ title, subtitle, children, footer }: AuthShellProps) {
  return (
    <div className="grid min-h-screen bg-surface-canvas lg:grid-cols-2">
      {/* Left Brand Panel */}
      <div className="hidden flex-col justify-between bg-navy-900 p-10 text-white lg:flex xl:p-14">
        <Link href="/login" className="w-fit rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400">
          <BrandLogo tone="light" />
        </Link>

        <div className="max-w-md space-y-6">
          <h1 className="text-3xl font-bold leading-tight tracking-tight xl:text-4xl">
            Financial clarity for Indian businesses &amp; agencies.
          </h1>
          <p className="text-sm leading-relaxed text-slate-300">
            Invoicing, payments, expenses, GST records, bookkeeping, and AI-powered insights
            inside strictly isolated business workspaces.
          </p>

          <ul className="space-y-3 pt-2 text-sm text-slate-200">
            <li className="flex items-start gap-3">
              <div className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-lg bg-white/10 text-emerald-400">
                <Building2 className="h-3.5 w-3.5" aria-hidden="true" />
              </div>
              <span>Multi-tenant business isolation with role-based access control.</span>
            </li>
            <li className="flex items-start gap-3">
              <div className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-lg bg-white/10 text-emerald-400">
                <Lock className="h-3.5 w-3.5" aria-hidden="true" />
              </div>
              <span>Memory-hard scrypt password hashing &amp; revocable HttpOnly sessions.</span>
            </li>
            <li className="flex items-start gap-3">
              <div className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-lg bg-white/10 text-emerald-400">
                <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
              </div>
              <span>Decimal-accurate INR (₹) financial schema backed by Alembic migrations.</span>
            </li>
          </ul>
        </div>

        <p className="text-xs text-slate-400">
          HisabFlow · Checkpoint 2 · Authentication &amp; Database Foundation
        </p>
      </div>

      {/* Right Form Panel */}
      <div className="flex flex-col items-center justify-center px-4 py-10 sm:px-6 lg:px-12">
        <div className="w-full max-w-md space-y-6">
          <div className="flex justify-center lg:hidden">
            <BrandLogo tone="dark" />
          </div>

          <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-card sm:p-8">
            <div className="mb-6">
              <h2 className="text-xl font-bold tracking-tight text-navy-900 sm:text-2xl">
                {title}
              </h2>
              <p className="mt-1.5 text-sm text-slate-500">{subtitle}</p>
            </div>
            {children}
          </div>

          {footer ? <div className="text-center text-sm text-slate-600">{footer}</div> : null}
        </div>
      </div>
    </div>
  );
}
