"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  Download,
  Eye,
  FilePlus2,
  FileText,
  Pencil,
  Search,
} from "lucide-react";
import { useAuth } from "@/components/auth/auth-context";
import { InvoiceStatusBadge } from "@/components/invoices/invoice-status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  ApiError,
  apiListInvoices,
  getInvoicePdfUrl,
  type InvoiceListItem,
  type InvoiceStatus,
} from "@/lib/api";
import { formatINR, toNumeric } from "@/lib/currency";

const STATUS_TABS: Array<{ value: InvoiceStatus | "all"; label: string }> = [
  { value: "all", label: "All" },
  { value: "draft", label: "Draft" },
  { value: "sent", label: "Sent" },
  { value: "partially_paid", label: "Partially Paid" },
  { value: "paid", label: "Paid" },
  { value: "overdue", label: "Overdue" },
  { value: "cancelled", label: "Cancelled" },
];

export default function InvoicesPage() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id ?? null;
  const canWrite = (activeBusiness?.role ?? "viewer") !== "viewer";

  const [invoices, setInvoices] = useState<InvoiceListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<InvoiceStatus | "all">("all");

  const loadInvoices = useCallback(async () => {
    if (!businessId) return;
    setLoading(true);
    setError(null);
    try {
      const data = await apiListInvoices(businessId, {
        search: search.trim() || undefined,
        status: statusFilter,
      });
      setInvoices(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load invoices.");
    } finally {
      setLoading(false);
    }
  }, [businessId, search, statusFilter]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadInvoices();
    }, 180);
    return () => window.clearTimeout(timer);
  }, [loadInvoices]);

  const totals = useMemo(() => {
    let invoiced = 0;
    let outstanding = 0;
    let draftCount = 0;
    for (const inv of invoices) {
      if (inv.status === "draft") {
        draftCount += 1;
      } else if (inv.status !== "cancelled") {
        invoiced += toNumeric(inv.total_amount);
        outstanding += toNumeric(inv.balance_due);
      }
    }
    return { invoiced, outstanding, draftCount };
  }, [invoices]);

  if (!businessId) {
    return (
      <Card className="p-8 text-center text-sm text-slate-500">
        Select or create a business workspace to manage invoices.
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-navy-900">Invoices</h2>
          <p className="text-xs text-slate-500">
            Create GST-compliant INR invoices with authoritative backend calculations and PDF export.
          </p>
        </div>
        {canWrite ? (
          <Link
            href="/invoices/new"
            className="inline-flex h-9 items-center justify-center gap-2 rounded-lg bg-navy-900 px-4 text-sm font-medium text-white shadow-sm transition-colors hover:bg-navy-800"
          >
            <FilePlus2 className="h-4 w-4" aria-hidden="true" />
            New Invoice
          </Link>
        ) : null}
      </div>

      {/* KPIs */}
      <div className="grid gap-4 sm:grid-cols-3">
        <Card>
          <CardContent className="p-5">
            <p className="text-xs font-medium text-slate-500">Active Invoiced Value</p>
            <p className="mt-1 text-2xl font-bold text-navy-900">
              {formatINR(totals.invoiced)}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <p className="text-xs font-medium text-slate-500">Balance Due</p>
            <p
              className={`mt-1 text-2xl font-bold ${
                totals.outstanding > 0 ? "text-negative" : "text-positive"
              }`}
            >
              {formatINR(totals.outstanding)}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <p className="text-xs font-medium text-slate-500">Draft Invoices</p>
            <p className="mt-1 text-2xl font-bold text-navy-900">{totals.draftCount}</p>
          </CardContent>
        </Card>
      </div>

      {/* Search & Status Tabs */}
      <Card>
        <CardContent className="space-y-3 p-4">
          <div className="relative">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search by invoice number or customer name…"
              aria-label="Search invoices"
              className="h-10 w-full rounded-lg border border-slate-300 bg-white pl-9 pr-3 text-sm text-navy-900 placeholder:text-slate-400 focus:border-navy-600 focus:outline-none focus:ring-2 focus:ring-navy-100"
            />
          </div>

          <div className="flex flex-wrap gap-1.5">
            {STATUS_TABS.map((tab) => {
              const active = statusFilter === tab.value;
              return (
                <button
                  key={tab.value}
                  type="button"
                  onClick={() => setStatusFilter(tab.value)}
                  className={`rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
                    active
                      ? "border-navy-900 bg-navy-900 text-white"
                      : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50 hover:text-navy-900"
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>
        </CardContent>
      </Card>

      {error ? (
        <div className="flex items-start gap-2 rounded-xl border border-negative-border bg-negative-soft p-3 text-xs text-negative">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      ) : null}

      <Card className="overflow-hidden">
        {loading ? (
          <div className="p-10 text-center text-sm text-slate-500">Loading invoices…</div>
        ) : invoices.length === 0 ? (
          <div className="flex flex-col items-center justify-center p-12 text-center">
            <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-navy-50 text-navy-800">
              <FileText className="h-6 w-6" aria-hidden="true" />
            </div>
            <h3 className="text-base font-semibold text-navy-900">No invoices yet</h3>
            <p className="mt-1 max-w-md text-xs text-slate-500">
              {search || statusFilter !== "all"
                ? "No invoices match your current filters."
                : "Create your first GST tax invoice to preview and export a professional PDF."}
            </p>
            {canWrite ? (
              <Link
                href="/invoices/new"
                className="mt-4 inline-flex h-9 items-center justify-center gap-2 rounded-lg bg-navy-900 px-4 text-sm font-medium text-white hover:bg-navy-800"
              >
                <FilePlus2 className="h-4 w-4" aria-hidden="true" />
                Create Invoice
              </Link>
            ) : null}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[780px] text-left text-sm">
              <thead className="border-b border-slate-200 bg-surface-canvas text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-5 py-3">Invoice #</th>
                  <th className="px-4 py-3">Customer</th>
                  <th className="px-4 py-3">Issue Date</th>
                  <th className="px-4 py-3">Due Date</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Total</th>
                  <th className="px-4 py-3 text-right">Balance</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {invoices.map((inv) => (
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
                        className="font-medium text-navy-800 hover:underline"
                      >
                        {inv.customer_name}
                      </Link>
                    </td>
                    <td className="px-4 py-3.5 text-xs text-slate-600">{inv.issue_date}</td>
                    <td className="px-4 py-3.5 text-xs text-slate-600">{inv.due_date || "—"}</td>
                    <td className="px-4 py-3.5">
                      <InvoiceStatusBadge status={inv.status} />
                    </td>
                    <td className="px-4 py-3.5 text-right text-xs font-semibold text-navy-900">
                      {formatINR(inv.total_amount)}
                    </td>
                    <td
                      className={`px-4 py-3.5 text-right text-xs font-semibold ${
                        toNumeric(inv.balance_due) > 0 ? "text-negative" : "text-slate-600"
                      }`}
                    >
                      {formatINR(inv.balance_due)}
                    </td>
                    <td className="px-5 py-3.5">
                      <div className="flex items-center justify-end gap-1.5">
                        <Link
                          href={`/invoices/${inv.id}`}
                          aria-label={`View ${inv.invoice_number}`}
                          className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-500 hover:bg-slate-100 hover:text-navy-900"
                        >
                          <Eye className="h-4 w-4" aria-hidden="true" />
                        </Link>
                        {inv.status === "draft" && canWrite ? (
                          <Link
                            href={`/invoices/${inv.id}/edit`}
                            aria-label={`Edit ${inv.invoice_number}`}
                            className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-500 hover:bg-slate-100 hover:text-navy-900"
                          >
                            <Pencil className="h-4 w-4" aria-hidden="true" />
                          </Link>
                        ) : null}
                        <a
                          href={getInvoicePdfUrl(businessId, inv.id)}
                          target="_blank"
                          rel="noopener noreferrer"
                          aria-label={`Download PDF for ${inv.invoice_number}`}
                          className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-500 hover:bg-slate-100 hover:text-navy-900"
                        >
                          <Download className="h-4 w-4" aria-hidden="true" />
                        </a>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
