import { ArrowLeftRight } from "lucide-react";
import { EmptyState } from "@/components/ui/empty-state";

export default function CashFlowPage() {
  return (
    <EmptyState
      icon={ArrowLeftRight}
      badgeLabel="No cash-flow data yet"
      title="Cash Flow analytics coming in an upcoming checkpoint"
      description="Visualize true inflows, outflows, net cash movement, and upcoming obligations computed strictly from persisted payment and expense records."
      highlights={[
        "Monthly inflow vs. outflow trends",
        "Green/red net movement indicators",
        "Upcoming receivables & payables",
        "Runway visibility for small teams",
      ]}
    />
  );
}
