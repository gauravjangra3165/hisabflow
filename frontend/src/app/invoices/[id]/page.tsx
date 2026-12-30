"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import {
  AlertCircle,
  ArrowLeft,
  CreditCard,
  Download,
  ExternalLink,
  MessageCircle,
  Pencil,
  Send,
  Trash2,
} from "lucide-react";
import { useAuth } from "@/components/auth/auth-context";
import { InvoiceStatusBadge } from "@/components/invoices/invoice-status-badge";
import { RecordPaymentModal } from "@/components/payments/record-payment-modal";
import { WhatsAppReminderModal } from "@/components/payments/whatsapp-reminder-modal";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  ApiError,
  apiDeleteInvoice,
  apiGetInvoice,
  apiListPayments,
  apiUpdateInvoiceStatus,
  getInvoicePdfUrl,
  getPaymentReceiptPdfUrl,
  type InvoiceDetail,
  type InvoiceStatus,
  type PaymentRecord,
} from "@/lib/api";
import { formatINR, toNumeric } from "@/lib/currency";
import { getStateName } from "@/lib/gst-states";

export default function InvoiceDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const invoiceId = params?.id;
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id ?? null;
  const role = activeBusiness?.role ?? "viewer";
  const canWrite = role !== "viewer";
  const canDelete = role === "owner" || role === "admin" || role === "accountant";

  const [invoice, setInvoice] = useState<InvoiceDetail | null>(null);
  const [payments, setPayments] = useState<PaymentRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [paymentModalOpen, setPaymentModalOpen] = useState(false);
  const [waModalOpen, setWaModalOpen] = useState(false);

  const loadInvoice = useCallback(async () => {
    if (!businessId || !invoiceId) return;
    setLoading(true);
    setError(null);
    try {
      const [data, payList] = await Promise.all([
        apiGetInvoice(businessId, invoiceId),
        apiListPayments(businessId, { invoice_id: invoiceId }),
      ]);
      setInvoice(data);
      setPayments(payList);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load invoice.");
    } finally {
      setLoading(false);
    }
  }, [businessId, invoiceId]);

  useEffect(() => {
    void loadInvoice();
  }, [loadInvoice]);

  const handleStatusChange = async (nextStatus: InvoiceStatus) => {
    if (!businessId || !invoice) return;
    setBusy(true);
    setError(null);
    try {
      const updated = await apiUpdateInvoiceStatus(businessId, invoice.id, nextStatus);
      setInvoice(updated);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update invoice status.");
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async () => {
    if (!businessId || !invoice) return;
    setBusy(true);
    setError(null);
    try {
      await apiDeleteInvoice(businessId, invoice.id);
      router.replace("/invoices");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to delete draft invoice.");
      setBusy(false);
    }
  };

  if (loading) {
    return <Card className="p-10 text-center text-sm text-slate-500">Loading invoice…</Card>;
  }

  if (!invoice || !businessId) {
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

  const isDraft = invoice.status === "draft";
  const pdfDownloadUrl = getInvoicePdfUrl(businessId, invoice.id, false);
  const pdfPreviewUrl = getInvoicePdfUrl(businessId, invoice.id, true);

  return (
    <div className="space-y-6">
      {/* Toolbar */}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <Link
            href="/invoices"
            className="mb-1 inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-navy-900"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            Back to Invoices
          </Link>
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="text-2xl font-bold tracking-tight text-navy-900">
              {invoice.invoice_number}
            </h2>
            <InvoiceStatusBadge status={invoice.status} />
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <a
            href={pdfPreviewUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex h-8 items-center justify-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 text-xs font-medium text-navy-900 hover:bg-slate-50"
          >
            <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
            Preview PDF
          </a>
          <a
            href={pdfDownloadUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex h-8 items-center justify-center gap-1.5 rounded-lg bg-navy-900 px-3 text-xs font-medium text-white hover:bg-navy-800"
          >
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            Download PDF
          </a>

          {canWrite && isDraft ? (
            <>
              <Link
                href={`/invoices/${invoice.id}/edit`}
                className="inline-flex h-8 items-center justify-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 text-xs font-medium text-navy-900 hover:bg-slate-50"
              >
                <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                Edit Draft
              </Link>
              <Button
                size="sm"
                variant="secondary"
                disabled={busy}
                onClick={() => void handleStatusChange("sent")}
              >
                <Send className="h-3.5 w-3.5" aria-hidden="true" />
                Mark as Sent
              </Button>
            </>
          ) : null}

          {canWrite &&
          (invoice.status === "sent" ||
            invoice.status === "partially_paid" ||
            invoice.status === "overdue") &&
          toNumeric(invoice.balance_due) > 0 ? (
            <>
              <Button
                size="sm"
                variant="outline"
                onClick={() => setWaModalOpen(true)}
              >
                <MessageCircle className="h-3.5 w-3.5 text-positive" aria-hidden="true" />
                WhatsApp Remind
              </Button>
              <Button
                size="sm"
                onClick={() => setPaymentModalOpen(true)}
              >
                <CreditCard className="h-3.5 w-3.5" aria-hidden="true" />
                Record Payment
              </Button>
              {invoice.status !== "overdue" ? (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={busy}
                  onClick={() => void handleStatusChange("overdue")}
                >
                  Mark Overdue
                </Button>
              ) : null}
            </>
          ) : null}

          {canWrite && (isDraft || invoice.status === "sent" || invoice.status === "overdue") ? (
            <Button
              size="sm"
              variant="outline"
              disabled={busy}
              onClick={() => void handleStatusChange("cancelled")}
            >
              Cancel Invoice
            </Button>
          ) : null}

          {canDelete && isDraft ? (
            <Button size="sm" variant="ghost" disabled={busy} onClick={() => void handleDelete()}>
              <Trash2 className="h-3.5 w-3.5 text-negative" aria-hidden="true" />
              <span className="text-negative">Delete</span>
            </Button>
          ) : null}
        </div>
      </div>

      {error ? (
        <div className="flex items-start gap-2 rounded-xl border border-negative-border bg-negative-soft p-3 text-xs text-negative">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      ) : null}

      {/* Professional Invoice Preview Sheet */}
      <Card className="overflow-hidden">
        {/* Navy Invoice Header */}
        <div className="flex flex-col gap-4 bg-navy-900 p-6 text-white sm:flex-row sm:items-start sm:justify-between sm:p-8">
          <div className="space-y-1">
            <h3 className="text-xl font-bold">{invoice.business.name}</h3>
            {invoice.business.legal_name ? (
              <p className="text-xs text-slate-300">{invoice.business.legal_name}</p>
            ) : null}
            {invoice.business.gstin ? (
              <p className="font-mono text-xs text-emerald-300">
                GSTIN: {invoice.business.gstin}
              </p>
            ) : null}
            {invoice.business.city ? (
              <p className="text-xs text-slate-300">{invoice.business.city}</p>
            ) : null}
          </div>

          <div className="space-y-1 sm:text-right">
            <p className="text-xs font-semibold uppercase tracking-widest text-emerald-300">
              Tax Invoice
            </p>
            <p className="text-lg font-bold">{invoice.invoice_number}</p>
            <p className="text-xs text-slate-300">Issue Date: {invoice.issue_date}</p>
            <p className="text-xs text-slate-300">Due Date: {invoice.due_date || "—"}</p>
            <p className="text-xs text-slate-300">
              Place of Supply: {getStateName(invoice.place_of_supply)}
            </p>
          </div>
        </div>

        <CardContent className="space-y-6 p-6 sm:p-8">
          {/* Bill To + Balance Box */}
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="rounded-xl border border-slate-200 p-4">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                Bill To
              </p>
              <Link
                href={`/customers/${invoice.customer.id}`}
                className="mt-1 inline-block text-sm font-bold text-navy-900 hover:underline"
              >
                {invoice.customer.name}
              </Link>
              {invoice.customer.company_name ? (
                <p className="text-xs text-slate-600">{invoice.customer.company_name}</p>
              ) : null}
              {invoice.customer.gstin ? (
                <p className="mt-1 font-mono text-xs text-slate-700">
                  GSTIN: {invoice.customer.gstin}
                </p>
              ) : null}
              {invoice.customer.billing_address ? (
                <p className="mt-1 text-xs text-slate-600">{invoice.customer.billing_address}</p>
              ) : null}
              <p className="mt-1 text-xs text-slate-500">
                {[invoice.customer.email, invoice.customer.phone].filter(Boolean).join(" · ")}
              </p>
            </div>

            <div className="flex flex-col justify-center rounded-xl border border-navy-100 bg-navy-50 p-4 text-sm">
              <div className="flex justify-between py-1">
                <span className="text-slate-600">Total Amount</span>
                <span className="font-bold text-navy-900">{formatINR(invoice.total_amount)}</span>
              </div>
              <div className="flex justify-between py-1">
                <span className="text-slate-600">Amount Paid</span>
                <span className="font-semibold text-positive">
                  {formatINR(invoice.amount_paid)}
                </span>
              </div>
              <div className="mt-1 flex justify-between border-t border-navy-100 pt-2">
                <span className="font-semibold text-navy-900">Balance Due</span>
                <span
                  className={`font-bold ${
                    toNumeric(invoice.balance_due) > 0 ? "text-negative" : "text-positive"
                  }`}
                >
                  {formatINR(invoice.balance_due)}
                </span>
              </div>
            </div>
          </div>

          {/* Line Items */}
          <div className="overflow-x-auto rounded-xl border border-slate-200">
            <table className="w-full min-w-[680px] text-left text-sm">
              <thead className="bg-surface-canvas text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-3">Description</th>
                  <th className="px-3 py-3">HSN/SAC</th>
                  <th className="px-3 py-3 text-right">Qty</th>
                  <th className="px-3 py-3 text-right">Rate</th>
                  <th className="px-3 py-3 text-right">Discount</th>
                  <th className="px-3 py-3 text-right">GST</th>
                  <th className="px-4 py-3 text-right">Total</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {invoice.items.map((item) => (
                  <tr key={item.id}>
                    <td className="px-4 py-3 font-medium text-navy-900">{item.description}</td>
                    <td className="px-3 py-3 font-mono text-xs text-slate-600">
                      {item.hsn_sac_code || "—"}
                    </td>
                    <td className="px-3 py-3 text-right text-xs text-slate-700">
                      {toNumeric(item.quantity)}
                    </td>
                    <td className="px-3 py-3 text-right text-xs text-slate-700">
                      {formatINR(item.unit_price)}
                    </td>
                    <td className="px-3 py-3 text-right text-xs text-slate-700">
                      {formatINR(item.discount_amount)}
                    </td>
                    <td className="px-3 py-3 text-right text-xs text-slate-700">
                      {toNumeric(item.tax_rate)}%
                    </td>
                    <td className="px-4 py-3 text-right text-xs font-semibold text-navy-900">
                      {formatINR(item.line_total)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Totals Breakdown */}
          <div className="flex justify-end">
            <dl className="w-full max-w-xs space-y-2 text-sm">
              <div className="flex justify-between text-slate-600">
                <dt>Subtotal (Gross)</dt>
                <dd className="font-medium text-navy-900">{formatINR(invoice.subtotal)}</dd>
              </div>
              {toNumeric(invoice.discount_amount) > 0 ? (
                <div className="flex justify-between text-slate-600">
                  <dt>Total Discount</dt>
                  <dd className="font-medium text-negative">
                    - {formatINR(invoice.discount_amount)}
                  </dd>
                </div>
              ) : null}
              {invoice.is_inter_state ? (
                <div className="flex justify-between text-slate-600">
                  <dt>IGST</dt>
                  <dd className="font-medium text-navy-900">{formatINR(invoice.igst_amount)}</dd>
                </div>
              ) : (
                <>
                  <div className="flex justify-between text-slate-600">
                    <dt>CGST</dt>
                    <dd className="font-medium text-navy-900">{formatINR(invoice.cgst_amount)}</dd>
                  </div>
                  <div className="flex justify-between text-slate-600">
                    <dt>SGST</dt>
                    <dd className="font-medium text-navy-900">{formatINR(invoice.sgst_amount)}</dd>
                  </div>
                </>
              )}
              <div className="flex justify-between rounded-xl bg-navy-900 px-4 py-3 font-bold text-white">
                <dt>Grand Total</dt>
                <dd className="text-emerald-300">{formatINR(invoice.total_amount)}</dd>
              </div>
            </dl>
          </div>

          {/* Notes & Terms */}
          {invoice.notes || invoice.terms ? (
            <div className="grid gap-4 rounded-xl border border-slate-200 bg-surface-canvas p-4 text-xs sm:grid-cols-2">
              {invoice.notes ? (
                <div>
                  <p className="font-semibold uppercase tracking-wider text-slate-500">Notes</p>
                  <p className="mt-1 whitespace-pre-line text-slate-700">{invoice.notes}</p>
                </div>
              ) : null}
              {invoice.terms ? (
                <div>
                  <p className="font-semibold uppercase tracking-wider text-slate-500">
                    Payment Terms
                  </p>
                  <p className="mt-1 whitespace-pre-line text-slate-700">{invoice.terms}</p>
                </div>
              ) : null}
            </div>
          ) : null}
        </CardContent>
      </Card>

      {/* Recorded Payments */}
      <Card className="overflow-hidden">
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>Recorded Payments ({payments.length})</CardTitle>
          {canWrite &&
          toNumeric(invoice.balance_due) > 0 &&
          invoice.status !== "draft" &&
          invoice.status !== "cancelled" ? (
            <Button size="sm" variant="secondary" onClick={() => setPaymentModalOpen(true)}>
              <CreditCard className="h-3.5 w-3.5" aria-hidden="true" />
              Record Payment
            </Button>
          ) : null}
        </CardHeader>
        {payments.length === 0 ? (
          <CardContent className="pb-6 text-xs text-slate-500">
            No payments recorded against this invoice yet.
          </CardContent>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[600px] text-left text-sm">
              <thead className="border-y border-slate-200 bg-surface-canvas text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-5 py-2.5">Receipt #</th>
                  <th className="px-4 py-2.5">Date</th>
                  <th className="px-4 py-2.5">Method</th>
                  <th className="px-4 py-2.5">Reference</th>
                  <th className="px-4 py-2.5 text-right">Amount</th>
                  <th className="px-5 py-2.5 text-right">Receipt</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {payments.map((pay) => (
                  <tr key={pay.id}>
                    <td className="px-5 py-3 font-mono text-xs font-semibold text-navy-900">
                      {pay.receipt_number || pay.id.slice(0, 8)}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">{pay.payment_date}</td>
                    <td className="px-4 py-3 text-xs uppercase text-slate-700">
                      {pay.method.replace("_", " ")}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-600">
                      {pay.reference_number || "—"}
                    </td>
                    <td className="px-4 py-3 text-right text-xs font-bold text-positive">
                      {formatINR(pay.amount)}
                    </td>
                    <td className="px-5 py-3 text-right">
                      <a
                        href={getPaymentReceiptPdfUrl(businessId, pay.id, false)}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-xs font-medium text-navy-800 hover:underline"
                      >
                        <Download className="h-3.5 w-3.5" aria-hidden="true" />
                        PDF
                      </a>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Audit History */}
      <Card>
        <CardHeader>
          <CardTitle>Audit History</CardTitle>
        </CardHeader>
        <CardContent>
          {invoice.audit_history.length === 0 ? (
            <p className="text-xs text-slate-500">No audit records available.</p>
          ) : (
            <ul className="space-y-2.5 text-xs">
              {invoice.audit_history.map((entry) => (
                <li
                  key={entry.id}
                  className="flex flex-col justify-between gap-1 rounded-lg border border-slate-100 bg-surface-canvas px-3.5 py-2.5 sm:flex-row sm:items-center"
                >
                  <span className="font-medium text-navy-900">
                    {entry.action}
                    {entry.details && typeof entry.details.to === "string"
                      ? ` → ${entry.details.to}`
                      : ""}
                  </span>
                  <span className="text-slate-400">
                    {new Date(entry.created_at).toLocaleString()}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      <RecordPaymentModal
        businessId={businessId}
        open={paymentModalOpen}
        onClose={() => setPaymentModalOpen(false)}
        onRecorded={() => void loadInvoice()}
        invoices={[
          {
            id: invoice.id,
            invoice_number: invoice.invoice_number,
            customer_name: invoice.customer.name,
            balance_due: invoice.balance_due,
          },
        ]}
        preselectedInvoiceId={invoice.id}
      />

      <WhatsAppReminderModal
        businessId={businessId}
        invoiceId={invoice.id}
        open={waModalOpen}
        onClose={() => setWaModalOpen(false)}
      />
    </div>
  );
}
