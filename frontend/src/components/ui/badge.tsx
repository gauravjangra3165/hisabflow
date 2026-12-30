import type { HTMLAttributes } from "react";
import { cn } from "@/lib/cn";

type BadgeVariant = "positive" | "negative" | "warning" | "neutral" | "navy";

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
}

const VARIANT_CLASSES: Record<BadgeVariant, string> = {
  positive: "bg-positive-soft text-positive border-positive-border",
  negative: "bg-negative-soft text-negative border-negative-border",
  warning: "bg-amber-50 text-amber-700 border-amber-200",
  neutral: "bg-slate-100 text-slate-600 border-slate-200",
  navy: "bg-navy-50 text-navy-800 border-navy-100",
};

export function Badge({ variant = "neutral", className, ...props }: BadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium",
        VARIANT_CLASSES[variant],
        className
      )}
      {...props}
    />
  );
}
