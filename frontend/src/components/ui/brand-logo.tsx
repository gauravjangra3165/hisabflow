import { cn } from "@/lib/cn";

export interface BrandLogoProps {
  tone?: "light" | "dark";
  className?: string;
}

export function BrandLogo({ tone = "light", className }: BrandLogoProps) {
  const isLight = tone === "light";

  return (
    <div className={cn("inline-flex items-center gap-2.5", className)}>
      <div
        className={cn(
          "flex h-9 w-9 shrink-0 items-center justify-center rounded-xl",
          isLight
            ? "bg-white/10 ring-1 ring-white/20"
            : "bg-navy-900 ring-1 ring-navy-800"
        )}
      >
        <svg
          width="20"
          height="20"
          viewBox="0 0 24 24"
          fill="none"
          aria-hidden="true"
        >
          <path
            d="M5 17V7M11 17V10M17 17V5"
            stroke="#34D399"
            strokeWidth="2.4"
            strokeLinecap="round"
          />
          <path
            d="M4 17H20"
            stroke="#FFFFFF"
            strokeWidth="2"
            strokeLinecap="round"
            opacity="0.85"
          />
        </svg>
      </div>
      <div className="flex flex-col leading-none">
        <span
          className={cn(
            "text-base font-bold tracking-tight",
            isLight ? "text-white" : "text-navy-900"
          )}
        >
          Hisab<span className="text-emerald-400">Flow</span>
        </span>
        <span
          className={cn(
            "mt-0.5 text-[10px] font-medium uppercase tracking-widest",
            isLight ? "text-slate-300/80" : "text-slate-500"
          )}
        >
          Finance · INR
        </span>
      </div>
    </div>
  );
}
