import { Badge } from "@/components/ui/badge";
import type { InvoiceStatus } from "@/lib/api";

const STATUS_CONFIG: Record<
  InvoiceStatus,
  { label: string; variant: "positive" | "negative" | "warning" | "neutral" | "navy" }
> = {
  draft: { label: "Draft", variant: "neutral" },
  sent: { label: "Sent", variant: "navy" },
  partially_paid: { label: "Partially Paid", variant: "warning" },
  paid: { label: "Paid", variant: "positive" },
  overdue: { label: "Overdue", variant: "negative" },
  cancelled: { label: "Cancelled", variant: "neutral" },
};

export function InvoiceStatusBadge({ status }: { status: InvoiceStatus }) {
  const cfg = STATUS_CONFIG[status] ?? { label: status, variant: "neutral" as const };
  return <Badge variant={cfg.variant}>{cfg.label}</Badge>;
}
