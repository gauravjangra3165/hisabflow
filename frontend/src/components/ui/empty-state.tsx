import Link from "next/link";
import type { LucideIcon } from "lucide-react";
import { ArrowLeft } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";

export interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  description: string;
  badgeLabel?: string;
  backHref?: string;
  backLabel?: string;
  highlights?: string[];
}

export function EmptyState({
  icon: Icon,
  title,
  description,
  badgeLabel = "No records yet",
  backHref = "/",
  backLabel = "Back to Dashboard",
  highlights,
}: EmptyStateProps) {
  return (
    <Card className="p-8 sm:p-12">
      <div className="mx-auto flex max-w-xl flex-col items-center text-center">
        <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl border border-navy-100 bg-navy-50 text-navy-800">
          <Icon className="h-7 w-7" aria-hidden="true" />
        </div>
        <Badge variant="navy" className="mb-3">
          {badgeLabel}
        </Badge>
        <h2 className="text-xl font-semibold tracking-tight text-navy-900">{title}</h2>
        <p className="mt-2 text-sm leading-relaxed text-slate-600">{description}</p>

        {highlights && highlights.length > 0 ? (
          <div className="mt-6 w-full rounded-xl border border-slate-200 bg-surface-canvas p-4 text-left">
            <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
              Planned capabilities
            </p>
            <ul className="grid gap-2 text-sm text-slate-700 sm:grid-cols-2">
              {highlights.map((item) => (
                <li key={item} className="flex items-start gap-2">
                  <span
                    className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-navy-600"
                    aria-hidden="true"
                  />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        {backHref ? (
          <Link
            href={backHref}
            className="mt-6 inline-flex h-9 items-center justify-center gap-2 rounded-lg border border-slate-300 bg-white px-4 text-sm font-medium text-navy-900 transition-colors hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-navy-500 focus-visible:ring-offset-2"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            {backLabel}
          </Link>
        ) : null}
      </div>
    </Card>
  );
}
