import type { InputHTMLAttributes } from "react";
import { cn } from "@/lib/cn";

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  helperText?: string;
  error?: string;
}

export function Input({ label, helperText, error, id, className, ...props }: InputProps) {
  return (
    <div className="flex flex-col gap-1.5">
      {label ? (
        <label htmlFor={id} className="text-xs font-medium text-navy-900">
          {label}
        </label>
      ) : null}
      <input
        id={id}
        className={cn(
          "h-10 w-full rounded-lg border bg-white px-3 text-sm text-navy-900 placeholder:text-slate-400",
          "transition-colors focus:border-navy-600 focus:outline-none focus:ring-2 focus:ring-navy-100",
          "disabled:cursor-not-allowed disabled:bg-slate-50 disabled:text-slate-500",
          error ? "border-negative focus:border-negative focus:ring-negative-soft" : "border-slate-300",
          className
        )}
        {...props}
      />
      {error ? (
        <p className="text-xs text-negative">{error}</p>
      ) : helperText ? (
        <p className="text-xs text-slate-500">{helperText}</p>
      ) : null}
    </div>
  );
}
