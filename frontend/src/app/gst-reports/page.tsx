import { FileBarChart2 } from "lucide-react";
import { EmptyState } from "@/components/ui/empty-state";

export default function GstReportsPage() {
  return (
    <EmptyState
      icon={FileBarChart2}
      badgeLabel="No GST records yet"
      title="GST Reports coming in an upcoming checkpoint"
      description="Generate organized GST record summaries for outward supplies, inward ITC claims, and period-wise tax liability tailored for Indian businesses."
      highlights={[
        "CGST / SGST / IGST breakdowns",
        "Monthly & quarterly filing views",
        "Outward vs. input tax summaries",
        "Exportable accountant-ready records",
      ]}
    />
  );
}
