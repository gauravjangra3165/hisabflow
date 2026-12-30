"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  Ban,
  CreditCard,
  Download,
  ExternalLink,
  MessageCircle,
  Plus,
  Search,
} from "lucide-react";
import { useAuth } from "@/components/auth/auth-context";
import { InvoiceStatusBadge } from "@/components/invoices/invoice-status-badge";
import { RecordPaymentModal } from "@/components/payments/record-payment-modal";
import { WhatsAppReminderModal } from "@/components/payments/whatsapp-reminder-modal";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  ApiError,
  apiGetPaymentsSummary,
  apiListPayments,
  apiVoidPayment,
  getPaymentReceiptPdfUrl,
  type PaymentMethodType,
  type PaymentRecord,
  type PaymentSummary,
} from "@/lib/api";
import { formatINR } from "@/lib/currency";

type ActiveTab = "history" | "outstanding" | "overdue";

export default function PaymentsPage() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id ?? null;
  const role = activeBusiness?.role ?? "viewer";
  const canWrite = role !== "viewer";
  const canVoid = role === "owner" || role === "admin" || role === "accountant";

  const [tab, setTab] = useState<ActiveTab>("history");
  const [summary, setSummary] = useState<PaymentSummary | null>(null);
  const [payments, setPayments] = useState<PaymentRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [search, setSearch] = useState("");
  const [methodFilter, setMethodFilter] = useState<PaymentMethodType | "all">("all");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [includeVoided, setIncludeVoided] = useState(false);

  const [recordModalOpen, setRecordModalOpen] = useState(false);
  const [preselectedInvoiceId, setPreselectedInvoiceId] = useState<string | undefined>(
    undefined
  );
  const [waInvoiceId, setWaInvoiceId] = useState<string | null>(null);
  const [voidTarget, setVoidTarget] = useState<PaymentRecord | null>(null);
  const [voidReason, setVoidReason] = useState("");
  const [voidBusy, setVoidBusy] = useState(false);

  const loadData = useCallback(async () => {
    if (!businessId) return;
    setLoading(true);
    setError(null);
    try {
      const [sumData, payList] = await Promise.all([
        apiGetPaymentsSummary(businessId),
        apiListPayments(businessId, {
          search: search.trim() || undefined,
          method: methodFilter,
          from_date: fromDate || undefined,
          to_date: toDate || undefined,
          include_voided: includeVoided,
        }),
      ]);
      setSummary(sumData);
      setPayments(payList);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load payments.");
    } finally {
      setLoading(false);
    }
  }, [businessId, search, methodFilter, fromDate, toDate, includeVoided]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadData();
    }, 180);
    return () => window.clearTimeout(timer);
  }, [loadData]);

  const handleConfirmVoid = async () => {
    if (!businessId || !voidTarget) return;
    if (voidReason.trim().length < 3) {
      setError("Please enter a reason (at least 3 characters) to void this payment.");
      return;
    }
    setVoidBusy(true);
    setError(null);
    try {
      await apiVoidPayment(businessId, voidTarget.id, voidReason.trim());
      setVoidTarget(null);
      setVoidReason("");
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to void payment.");
    } finally {
      setVoidBusy(false);
    }
  };

  if (!businessId) {
    return (
      <Card className="p-8 text-center text-sm text-slate-500">
        Select or create a business workspace to track payments.
      </Card>
    );
  }

  const outstandingInvoices = summary?.outstanding_invoices ?? [];
  const overdueInvoices = summary?.overdue_invoices ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-navy-900">Payments</h2>
          <p className="text-xs text-slate-500">
            Track partial &amp; full collections, overdue balances, receipts, and WhatsApp reminders.
          </p>
        </div>
        {canWrite ? (
          <Button
            disabled={outstandingInvoices.length === 0}
            onClick={() => {
              setPreselectedInvoiceId(undefined);
              setRecordModalOpen(true);
            }}
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            Record Payment
          </Button>
        ) : null}
      </div>

      {/* KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Card>
          <CardContent className="p-5">
            <p className="text-xs font-medium text-slate-500">Total Collected</p>
            <p className="mt-1 text-2xl font-bold text-positive">
              {formatINR(summary?.total_collected ?? 0)}
            </p>
            <p className="mt-1 text-xs text-slate-400">
              {summary?.payment_count ?? 0} active payment(s)
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <p className="text-xs font-medium text-slate-500">Total Outstanding</p>
            <p className="mt-1 text-2xl font-bold text-navy-900">
              {formatINR(summary?.total_outstanding ?? 0)}
            </p>
            <p className="mt-1 text-xs text-slate-400">
              {summary?.outstanding_count ?? 0} invoice(s) unpaid
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <p className="text-xs font-medium text-slate-500">Overdue Amount</p>
            <p
              className={`mt-1 text-2xl font-bold ${
                (summary?.overdue_count ?? 0) > 0 ? "text-negative" : "text-positive"
              }`}
            >
              {formatINR(summary?.overdue_amount ?? 0)}
            </p>
            <p className="mt-1 text-xs text-slate-400">
              {summary?.overdue_count ?? 0} overdue invoice(s)
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <p className="text-xs font-medium text-slate-500">Audit Integrity</p>
            <p className="mt-1 text-sm font-semibold text-navy-900">Immutable Ledger</p>
            <p className="mt-1 text-xs text-slate-400">
              Hard delete disabled; voiding reverses &amp; logs entries.
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => setTab("history")}
          className={`rounded-full border px-4 py-1.5 text-xs font-semibold transition-colors ${
            tab === "history"
              ? "border-navy-900 bg-navy-900 text-white"
              : "border-slate-200 bg-white text-slate-600 hover:text-navy-900"
          }`}
        >
          Payment History ({payments.length})
        </button>
        <button
          type="button"
          onClick={() => setTab("outstanding")}
          className={`rounded-full border px-4 py-1.5 text-xs font-semibold transition-colors ${
            tab === "outstanding"
              ? "border-navy-900 bg-navy-900 text-white"
              : "border-slate-200 bg-white text-slate-600 hover:text-navy-900"
          }`}
        >
          Outstanding Invoices ({outstandingInvoices.length})
        </button>
        <button
          type="button"
          onClick={() => setTab("overdue")}
          className={`rounded-full border px-4 py-1.5 text-xs font-semibold transition-colors ${
            tab === "overdue"
              ? "border-negative bg-negative text-white"
              : "border-slate-200 bg-white text-slate-600 hover:text-navy-900"
          }`}
        >
          Overdue ({overdueInvoices.length})
        </button>
      </div>

      {error ? (
        <div className="flex items-start gap-2 rounded-xl border border-negative-border bg-negative-soft p-3 text-xs text-negative">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      ) : null}

      {/* History Tab */}
      {tab === "history" ? (
        <>
          <Card>
            <CardContent className="grid gap-3 p-4 md:grid-cols-5">
              <div className="relative md:col-span-2">
                <Search
                  className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                  aria-hidden="true"
                />
                <input
                  type="search"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search receipt #, UTR/ref, invoice #, customer…"
                  className="h-10 w-full rounded-lg border border-slate-300 bg-white pl-9 pr-3 text-sm text-navy-900 placeholder:text-slate-400 focus:border-navy-600 focus:outline-none"
                />
              </div>
              <select
                value={methodFilter}
                onChange={(e) =>
                  setMethodFilter(e.target.value as PaymentMethodType | "all")
                }
                aria-label="Filter by payment method"
                className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-xs font-medium text-navy-900 focus:border-navy-600 focus:outline-none"
              >
                <option value="all">All Methods</option>
                <option value="upi">UPI</option>
                <option value="bank_transfer">Bank Transfer</option>
                <option value="cash">Cash</option>
                <option value="card">Card</option>
                <option value="neft">NEFT</option>
                <option value="rtgs">RTGS</option>
                <option value="imps">IMPS</option>
                <option value="cheque">Cheque</option>
                <option value="other">Other</option>
              </select>
              <input
                type="date"
                value={fromDate}
                onChange={(e) => setFromDate(e.target.value)}
                aria-label="From date"
                className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-xs text-navy-900 focus:border-navy-600 focus:outline-none"
              />
              <div className="flex items-center justify-between gap-2">
                <input
                  type="date"
                  value={toDate}
                  onChange={(e) => setToDate(e.target.value)}
                  aria-label="To date"
                  className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-xs text-navy-900 focus:border-navy-600 focus:outline-none"
                />
              </div>
              <label className="flex items-center gap-2 text-xs text-slate-600 md:col-span-5">
                <input
                  type="checkbox"
                  checked={includeVoided}
                  onChange={(e) => setIncludeVoided(e.target.checked)}
                  className="rounded border-slate-300"
                />
                Show voided / reversed payments
              </label>
            </CardContent>
          </Card>

          <Card className="overflow-hidden">
            {loading ? (
              <div className="p-10 text-center text-sm text-slate-500">Loading payments…</div>
            ) : payments.length === 0 ? (
              <div className="flex flex-col items-center justify-center p-12 text-center">
                <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-navy-50 text-navy-800">
                  <CreditCard className="h-6 w-6" aria-hidden="true" />
                </div>
                <h3 className="text-base font-semibold text-navy-900">No payments recorded yet</h3>
                <p className="mt-1 max-w-md text-xs text-slate-500">
                  Record partial or full payments against sent invoices to track collections and generate receipts.
                </p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[820px] text-left text-sm">
                  <thead className="border-b border-slate-200 bg-surface-canvas text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    <tr>
                      <th className="px-5 py-3">Receipt #</th>
                      <th className="px-4 py-3">Invoice</th>
                      <th className="px-4 py-3">Customer</th>
                      <th className="px-4 py-3">Date</th>
                      <th className="px-4 py-3">Method</th>
                      <th className="px-4 py-3">Reference</th>
                      <th className="px-4 py-3 text-right">Amount</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-5 py-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {payments.map((pay) => (
                      <tr key={pay.id} className="hover:bg-slate-50/70">
                        <td className="px-5 py-3.5 font-mono text-xs font-semibold text-navy-900">
                          {pay.receipt_number || pay.id.slice(0, 8)}
                        </td>
                        <td className="px-4 py-3.5 text-xs">
                          {pay.invoice_id ? (
                            <Link
                              href={`/invoices/${pay.invoice_id}`}
                              className="font-medium text-navy-800 hover:underline"
                            >
                              {pay.invoice_number}
                            </Link>
                          ) : (
                            "—"
                          )}
                        </td>
                        <td className="px-4 py-3.5 text-xs text-slate-700">
                          {pay.customer_name || "—"}
                        </td>
                        <td className="px-4 py-3.5 text-xs text-slate-600">{pay.payment_date}</td>
                        <td className="px-4 py-3.5 text-xs uppercase text-slate-700">
                          {pay.method.replace("_", " ")}
                        </td>
                        <td className="px-4 py-3.5 font-mono text-xs text-slate-600">
                          {pay.reference_number || "—"}
                        </td>
                        <td
                          className={`px-4 py-3.5 text-right text-xs font-bold ${
                            pay.is_voided ? "text-slate-400 line-through" : "text-positive"
                          }`}
                        >
                          {formatINR(pay.amount)}
                        </td>
                        <td className="px-4 py-3.5">
                          <Badge variant={pay.is_voided ? "negative" : "positive"}>
                            {pay.is_voided ? "Voided" : "Recorded"}
                          </Badge>
                        </td>
                        <td className="px-5 py-3.5">
                          <div className="flex items-center justify-end gap-1.5">
                            <a
                              href={getPaymentReceiptPdfUrl(businessId, pay.id, true)}
                              target="_blank"
                              rel="noopener noreferrer"
                              title="Preview Receipt PDF"
                              aria-label={`Preview receipt ${pay.receipt_number || pay.id}`}
                              className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-500 hover:bg-slate-100 hover:text-navy-900"
                            >
                              <ExternalLink className="h-4 w-4" aria-hidden="true" />
                            </a>
                            <a
                              href={getPaymentReceiptPdfUrl(businessId, pay.id, false)}
                              target="_blank"
                              rel="noopener noreferrer"
                              title="Download Receipt PDF"
                              aria-label={`Download receipt ${pay.receipt_number || pay.id}`}
                              className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-500 hover:bg-slate-100 hover:text-navy-900"
                            >
                              <Download className="h-4 w-4" aria-hidden="true" />
                            </a>
                            {canVoid && !pay.is_voided ? (
                              <button
                                type="button"
                                onClick={() => {
                                  setVoidTarget(pay);
                                  setVoidReason("");
                                }}
                                title="Void / Reverse Payment"
                                aria-label={`Void payment ${pay.receipt_number || pay.id}`}
                                className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-400 hover:bg-negative-soft hover:text-negative"
                              >
                                <Ban className="h-4 w-4" aria-hidden="true" />
                              </button>
                            ) : null}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </>
      ) : (
        <Card className="overflow-hidden">
          {(() => {
            const list = tab === "overdue" ? overdueInvoices : outstandingInvoices;
            if (list.length === 0) {
              return (
                <div className="p-12 text-center text-sm text-slate-500">
                  {tab === "overdue"
                    ? "Great news — no overdue invoices."
                    : "All sent invoices are fully paid!"}
                </div>
              );
            }
            return (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[760px] text-left text-sm">
                  <thead className="border-b border-slate-200 bg-surface-canvas text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    <tr>
                      <th className="px-5 py-3">Invoice #</th>
                      <th className="px-4 py-3">Customer</th>
                      <th className="px-4 py-3">Due Date</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3 text-right">Total</th>
                      <th className="px-4 py-3 text-right">Balance Due</th>
                      <th className="px-5 py-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {list.map((inv) => (
                      <tr key={inv.id} className="hover:bg-slate-50/70">
                        <td className="px-5 py-3.5">
                          <Link
                            href={`/invoices/${inv.id}`}
                            className="font-semibold text-navy-900 hover:underline"
                          >
                            {inv.invoice_number}
                          </Link>
                        </td>
                        <td className="px-4 py-3.5 text-xs">
                          <Link
                            href={`/customers/${inv.customer_id}`}
                            className="text-navy-800 hover:underline"
                          >
                            {inv.customer_name}
                          </Link>
                        </td>
                        <td className="px-4 py-3.5 text-xs text-slate-600">
                          {inv.due_date || "—"}
                          {inv.is_overdue && inv.days_overdue > 0 ? (
                            <span className="ml-1.5 font-semibold text-negative">
                              ({inv.days_overdue}d late)
                            </span>
                          ) : null}
                        </td>
                        <td className="px-4 py-3.5">
                          <InvoiceStatusBadge status={inv.status} />
                        </td>
                        <td className="px-4 py-3.5 text-right text-xs text-slate-700">
                          {formatINR(inv.total_amount)}
                        </td>
                        <td className="px-4 py-3.5 text-right text-xs font-bold text-negative">
                          {formatINR(inv.balance_due)}
                        </td>
                        <td className="px-5 py-3.5">
                          <div className="flex items-center justify-end gap-1.5">
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() => setWaInvoiceId(inv.id)}
                            >
                              <MessageCircle className="h-3.5 w-3.5 text-positive" aria-hidden="true" />
                              Remind
                            </Button>
                            {canWrite ? (
                              <Button
                                size="sm"
                                onClick={() => {
                                  setPreselectedInvoiceId(inv.id);
                                  setRecordModalOpen(true);
                                }}
                              >
                                Record
                              </Button>
                            ) : null}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          })()}
        </Card>
      )}

      {/* Void Confirmation Modal */}
      {voidTarget ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-navy-950/60 p-4 backdrop-blur-[1px]"
          role="dialog"
          aria-modal="true"
          aria-label="Void Payment"
        >
          <div className="w-full max-w-md space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-elevated">
            <h3 className="text-base font-bold text-navy-900">
              Void Payment {voidTarget.receipt_number || voidTarget.id.slice(0, 8)}
            </h3>
            <p className="text-xs text-slate-600">
              This will mark the payment of{" "}
              <strong>{formatINR(voidTarget.amount)}</strong> as voided, record a compensating
              reversal entry, log an audit event, and recalculate the linked invoice balance.
            </p>
            <div className="flex flex-col gap-1.5">
              <label htmlFor="void-reason" className="text-xs font-medium text-navy-900">
                Reason for voiding *
              </label>
              <textarea
                id="void-reason"
                rows={2}
                value={voidReason}
                onChange={(e) => setVoidReason(e.target.value)}
                placeholder="e.g., Bounced cheque / Duplicate entry"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-navy-900 focus:border-navy-600 focus:outline-none"
              />
            </div>
            <div className="flex justify-end gap-2">
              <Button variant="outline" size="sm" onClick={() => setVoidTarget(null)}>
                Cancel
              </Button>
              <Button
                size="sm"
                className="bg-negative hover:bg-red-700"
                disabled={voidBusy}
                onClick={() => void handleConfirmVoid()}
              >
                {voidBusy ? "Voiding…" : "Confirm Void"}
              </Button>
            </div>
          </div>
        </div>
      ) : null}

      <RecordPaymentModal
        businessId={businessId}
        open={recordModalOpen}
        onClose={() => setRecordModalOpen(false)}
        onRecorded={() => void loadData()}
        invoices={outstandingInvoices}
        preselectedInvoiceId={preselectedInvoiceId}
      />

      <WhatsAppReminderModal
        businessId={businessId}
        invoiceId={waInvoiceId}
        open={Boolean(waInvoiceId)}
        onClose={() => setWaInvoiceId(null)}
      />
    </div>
  );
}
