"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { useAuth } from "@/components/auth/auth-context";
import { InvoiceForm } from "@/components/invoices/invoice-form";
import { Card } from "@/components/ui/card";

function NewInvoiceInner() {
  const searchParams = useSearchParams();
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id ?? null;

  if (!businessId) {
    return (
      <Card className="p-8 text-center text-sm text-slate-500">
        Select or create a business workspace before creating an invoice.
      </Card>
    );
  }

  return (
    <InvoiceForm
      businessId={businessId}
      initialCustomerId={searchParams.get("customer") ?? undefined}
      businessStateCode={activeBusiness?.gstin?.slice(0, 2) ?? null}
    />
  );
}

export default function NewInvoicePage() {
  return (
    <Suspense fallback={<Card className="p-8 text-center text-sm text-slate-500">Loading…</Card>}>
      <NewInvoiceInner />
    </Suspense>
  );
}
