"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { AlertCircle, ArrowLeft } from "lucide-react";
import { useAuth } from "@/components/auth/auth-context";
import { InvoiceForm } from "@/components/invoices/invoice-form";
import { Card } from "@/components/ui/card";
import { ApiError, apiGetInvoice, type InvoiceDetail } from "@/lib/api";

export default function EditInvoicePage() {
  const params = useParams<{ id: string }>();
  const invoiceId = params?.id;
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id ?? null;

  const [invoice, setInvoice] = useState<InvoiceDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!businessId || !invoiceId) return;
    let active = true;
    setLoading(true);
    apiGetInvoice(businessId, invoiceId)
      .then((data) => {
        if (active) setInvoice(data);
      })
      .catch((err: unknown) => {
        if (active) {
          setError(err instanceof ApiError ? err.message : "Failed to load invoice.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [businessId, invoiceId]);

  if (loading) {
    return <Card className="p-10 text-center text-sm text-slate-500">Loading draft invoice…</Card>;
  }

  if (error || !invoice || !businessId) {
    return (
      <div className="space-y-4">
        <Link
          href="/invoices"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-navy-800 hover:underline"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back to Invoices
        </Link>
        <div className="flex items-start gap-2 rounded-xl border border-negative-border bg-negative-soft p-4 text-sm text-negative">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error || "Invoice not found."}</span>
        </div>
      </div>
    );
  }

  if (invoice.status !== "draft") {
    return (
      <div className="space-y-4">
        <Link
          href={`/invoices/${invoice.id}`}
          className="inline-flex items-center gap-1.5 text-sm font-medium text-navy-800 hover:underline"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back to Invoice Preview
        </Link>
        <Card className="border-amber-200 bg-amber-50 p-6 text-sm text-amber-800">
          Finalized invoices with status <strong>{invoice.status}</strong> cannot be modified.
          Only draft invoices can be edited.
        </Card>
      </div>
    );
  }

  return (
    <InvoiceForm
      businessId={businessId}
      existingInvoice={invoice}
      businessStateCode={invoice.business.state_code ?? invoice.business.gstin?.slice(0, 2) ?? null}
    />
  );
}
