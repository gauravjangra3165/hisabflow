"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  AlertCircle,
  Archive,
  ArchiveRestore,
  ArrowLeft,
  Download,
  FilePlus2,
  Mail,
  MapPin,
  Pencil,
  Phone,
} from "lucide-react";
import { useAuth } from "@/components/auth/auth-context";
import { CustomerFormModal } from "@/components/customers/customer-form-modal";
import { InvoiceStatusBadge } from "@/components/invoices/invoice-status-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  ApiError,
  apiArchiveCustomer,
  apiGetCustomer,
  apiRestoreCustomer,
  getCustomerStatementPdfUrl,
  type CustomerDetail,
} from "@/lib/api";
import { formatINR, toNumeric } from "@/lib/currency";
import { getStateName } from "@/lib/gst-states";

export default function CustomerDetailPage() {
  const params = useParams<{ id: string }>();
  const customerId = params?.id;
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id ?? null;
  const role = activeBusiness?.role ?? "viewer";
  const canWrite = role !== "viewer";
  const canArchive = role === "owner" || role === "admin" || role === "accountant";

  const [customer, setCustomer] = useState<CustomerDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editOpen, setEditOpen] = useState(false);

  const loadCustomer = useCallback(async () => {
    if (!businessId || !customerId) return;
    setLoading(true);
    setError(null);
    try {
      const data = await apiGetCustomer(businessId, customerId);
      setCustomer(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load customer details.");
    } finally {
      setLoading(false);
    }
  }, [businessId, customerId]);

  useEffect(() => {
    void loadCustomer();
  }, [loadCustomer]);

  const handleArchiveToggle = async () => {
    if (!businessId || !customer) return;
    try {
      if (customer.is_active) {
        await apiArchiveCustomer(businessId, customer.id);
      } else {
        await apiRestoreCustomer(businessId, customer.id);
      }
      await loadCustomer();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not update status.");
    }
  };

  if (loading) {
    return <Card className="p-10 text-center text-sm text-slate-500">Loading customer…</Card>;
  }

  if (error || !customer) {
    return (
      <div className="space-y-4">
        <Link
          href="/customers"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-navy-800 hover:underline"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back to Customers
        </Link>
        <div className="flex items-start gap-2 rounded-xl border border-negative-border bg-negative-soft p-4 text-sm text-negative">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error || "Customer not found."}</span>
        </div>
      </div>
    );
  }

  const outstanding = toNumeric(customer.outstanding_balance);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <Link
            href="/customers"
            className="mb-1 inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-navy-900"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            Back to Customers
          </Link>
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="text-2xl font-bold tracking-tight text-navy-900">{customer.name}</h2>
            <Badge variant={customer.is_active ? "positive" : "neutral"}>
              {customer.is_active ? "Active" : "Archived"}
            </Badge>
          </div>
          {customer.company_name ? (
            <p className="text-sm text-slate-500">{customer.company_name}</p>
          ) : null}
        </div>

        <div className="flex flex-wrap gap-2">
          {businessId ? (
            <a
              href={getCustomerStatementPdfUrl(businessId, customer.id)}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex h-8 items-center justify-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 text-xs font-medium text-navy-900 hover:bg-slate-50"
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              Statement PDF
            </a>
          ) : null}
          {canWrite ? (
            <>
              <Button variant="outline" size="sm" onClick={() => setEditOpen(true)}>
                <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                Edit
              </Button>
              <Link
                href={`/invoices/new?customer=${encodeURIComponent(customer.id)}`}
                className="inline-flex h-8 items-center justify-center gap-1.5 rounded-lg bg-navy-900 px-3 text-xs font-medium text-white shadow-sm transition-colors hover:bg-navy-800"
              >
                <FilePlus2 className="h-3.5 w-3.5" aria-hidden="true" />
                New Invoice
              </Link>
            </>
          ) : null}
          {canArchive ? (
            <Button variant="outline" size="sm" onClick={() => void handleArchiveToggle()}>
              {customer.is_active ? (
                <>
                  <Archive className="h-3.5 w-3.5" aria-hidden="true" />
                  Archive
                </>
              ) : (
                <>
                  <ArchiveRestore className="h-3.5 w-3.5" aria-hidden="true" />
                  Restore
                </>
              )}
            </Button>
          ) : null}
        </div>
      </div>

      {/* Balance KPIs */}
      <div className="grid gap-4 sm:grid-cols-3">
        <Card>
          <CardContent className="p-5">
            <p className="text-xs font-medium text-slate-500">Total Invoiced</p>
            <p className="mt-1 text-2xl font-bold text-navy-900">
              {formatINR(customer.total_invoiced)}
            </p>
            <p className="mt-1 text-xs text-slate-400">{customer.invoice_count} invoice(s)</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <p className="text-xs font-medium text-slate-500">Total Paid</p>
            <p className="mt-1 text-2xl font-bold text-positive">
              {formatINR(customer.total_paid)}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <p className="text-xs font-medium text-slate-500">Outstanding Balance</p>
            <p
              className={`mt-1 text-2xl font-bold ${
                outstanding > 0 ? "text-negative" : "text-positive"
              }`}
            >
              {formatINR(outstanding)}
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Profile Info */}
      <Card>
        <CardHeader>
          <CardTitle>Customer Profile &amp; Tax Details</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-3">
          <div>
            <p className="text-xs font-medium text-slate-500">GSTIN</p>
            <p className="mt-0.5 font-mono text-navy-900">{customer.gstin || "Not provided"}</p>
          </div>
          <div>
            <p className="text-xs font-medium text-slate-500">State (GST Code)</p>
            <p className="mt-0.5 text-navy-900">{getStateName(customer.state_code)}</p>
          </div>
          <div>
            <p className="text-xs font-medium text-slate-500">Contact</p>
            <p className="mt-0.5 flex items-center gap-1.5 text-navy-900">
              <Mail className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
              {customer.email || "—"}
            </p>
            <p className="mt-0.5 flex items-center gap-1.5 text-navy-900">
              <Phone className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
              {customer.phone || "—"}
            </p>
          </div>
          <div className="sm:col-span-2 lg:col-span-3">
            <p className="text-xs font-medium text-slate-500">Billing Address</p>
            <p className="mt-0.5 flex items-start gap-1.5 text-navy-900">
              <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" aria-hidden="true" />
              {customer.billing_address || "No billing address recorded."}
            </p>
          </div>
          {customer.notes ? (
            <div className="sm:col-span-2 lg:col-span-3">
              <p className="text-xs font-medium text-slate-500">Notes</p>
              <p className="mt-0.5 text-slate-700">{customer.notes}</p>
            </div>
          ) : null}
        </CardContent>
      </Card>

      {/* Invoice Transaction History */}
      <Card className="overflow-hidden">
        <CardHeader>
          <CardTitle>Invoice History</CardTitle>
        </CardHeader>
        {customer.invoices.length === 0 ? (
          <CardContent className="pb-8 text-center text-xs text-slate-500">
            No invoices created for this customer yet.
          </CardContent>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-left text-sm">
              <thead className="border-y border-slate-200 bg-surface-canvas text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-5 py-3">Invoice #</th>
                  <th className="px-4 py-3">Issue Date</th>
                  <th className="px-4 py-3">Due Date</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Total</th>
                  <th className="px-5 py-3 text-right">Balance Due</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {customer.invoices.map((inv) => (
                  <tr key={inv.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3">
                      <Link
                        href={`/invoices/${inv.id}`}
                        className="font-semibold text-navy-900 hover:underline"
                      >
                        {inv.invoice_number}
                      </Link>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">{inv.issue_date}</td>
                    <td className="px-4 py-3 text-xs text-slate-600">{inv.due_date || "—"}</td>
                    <td className="px-4 py-3">
                      <InvoiceStatusBadge status={inv.status} />
                    </td>
                    <td className="px-4 py-3 text-right text-xs font-medium text-navy-900">
                      {formatINR(inv.total_amount)}
                    </td>
                    <td
                      className={`px-5 py-3 text-right text-xs font-semibold ${
                        toNumeric(inv.balance_due) > 0 ? "text-negative" : "text-positive"
                      }`}
                    >
                      {formatINR(inv.balance_due)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Payments History */}
      <Card className="overflow-hidden">
        <CardHeader>
          <CardTitle>Payment History</CardTitle>
        </CardHeader>
        {customer.payments.length === 0 ? (
          <CardContent className="pb-8 text-center text-xs text-slate-500">
            No payments recorded for this customer yet.
          </CardContent>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[540px] text-left text-sm">
              <thead className="border-y border-slate-200 bg-surface-canvas text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-5 py-3">Date</th>
                  <th className="px-4 py-3">Method</th>
                  <th className="px-4 py-3">Reference</th>
                  <th className="px-5 py-3 text-right">Amount</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {customer.payments.map((pay) => (
                  <tr key={pay.id}>
                    <td className="px-5 py-3 text-xs text-slate-600">{pay.payment_date}</td>
                    <td className="px-4 py-3 text-xs uppercase text-slate-700">{pay.method}</td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-600">
                      {pay.reference_number || "—"}
                    </td>
                    <td className="px-5 py-3 text-right text-xs font-semibold text-positive">
                      {formatINR(pay.amount)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {businessId ? (
        <CustomerFormModal
          businessId={businessId}
          customer={customer}
          open={editOpen}
          onClose={() => setEditOpen(false)}
          onSaved={() => void loadCustomer()}
        />
      ) : null}
    </div>
  );
}
