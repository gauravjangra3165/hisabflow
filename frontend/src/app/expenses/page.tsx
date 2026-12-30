"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  Archive,
  CheckCircle2,
  Paperclip,
  Pencil,
  Plus,
  Receipt,
  Search,
} from "lucide-react";
import { useAuth } from "@/components/auth/auth-context";
import { ExpenseFormModal } from "@/components/expenses/expense-form-modal";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  ApiError,
  apiArchiveExpense,
  apiGetExpenseReports,
  apiListExpenses,
  apiListVendors,
  apiMarkExpensePaid,
  getExpenseReceiptUrl,
  type ExpenseRecord,
  type ExpenseReport,
  type PaymentMethodType,
  type VendorSummary,
} from "@/lib/api";
import { formatINR, toNumeric } from "@/lib/currency";

const BAR_COLORS = [
  "bg-navy-900",
  "bg-navy-700",
  "bg-navy-500",
  "bg-emerald-600",
  "bg-slate-600",
  "bg-slate-400",
];

export default function ExpensesPage() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id ?? null;
  const role = activeBusiness?.role ?? "viewer";
  const canWrite = role !== "viewer";
  const canArchive = role === "owner" || role === "admin" || role === "accountant";

  const [expenses, setExpenses] = useState<ExpenseRecord[]>([]);
  const [vendors, setVendors] = useState<VendorSummary[]>([]);
  const [report, setReport] = useState<ExpenseReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [methodFilter, setMethodFilter] = useState<PaymentMethodType | "all">("all");
  const [archiveState, setArchiveState] = useState<"active" | "archived" | "all">("active");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<ExpenseRecord | null>(null);
  const [archiveTarget, setArchiveTarget] = useState<ExpenseRecord | null>(null);
  const [archiveReason, setArchiveReason] = useState("");
  const [archiveBusy, setArchiveBusy] = useState(false);

  const loadData = useCallback(async () => {
    if (!businessId) return;
    setLoading(true);
    setError(null);
    try {
      const [expList, repData, vendorList] = await Promise.all([
        apiListExpenses(businessId, {
          search: search.trim() || undefined,
          category: categoryFilter,
          payment_method: methodFilter,
          archive_state: archiveState,
          from_date: fromDate || undefined,
          to_date: toDate || undefined,
        }),
        apiGetExpenseReports(businessId),
        apiListVendors(businessId),
      ]);
      setExpenses(expList);
      setReport(repData);
      setVendors(vendorList);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load expenses.");
    } finally {
      setLoading(false);
    }
  }, [businessId, search, categoryFilter, methodFilter, archiveState, fromDate, toDate]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadData();
    }, 180);
    return () => window.clearTimeout(timer);
  }, [loadData]);

  const handleMarkPaid = async (exp: ExpenseRecord) => {
    if (!businessId) return;
    setError(null);
    try {
      await apiMarkExpensePaid(businessId, exp.id, {
        paid_at: new Date().toISOString().slice(0, 10),
        payment_method: exp.payment_method ?? "bank_transfer",
      });
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to mark expense paid.");
    }
  };

  const handleConfirmArchive = async () => {
    if (!businessId || !archiveTarget) return;
    if (archiveReason.trim().length < 3) {
      setError("Please enter a reason (at least 3 characters) to archive this expense.");
      return;
    }
    setArchiveBusy(true);
    setError(null);
    try {
      await apiArchiveExpense(businessId, archiveTarget.id, archiveReason.trim());
      setArchiveTarget(null);
      setArchiveReason("");
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to archive expense.");
    } finally {
      setArchiveBusy(false);
    }
  };

  if (!businessId) {
    return (
      <Card className="p-8 text-center text-sm text-slate-500">
        Select or create a business workspace to manage expenses.
      </Card>
    );
  }

  const maxCategory = Math.max(
    1,
    ...(report?.by_category.map((c) => toNumeric(c.total_amount)) ?? [0])
  );
  const maxMonth = Math.max(
    1,
    ...(report?.by_month.map((m) => toNumeric(m.total_amount)) ?? [0])
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-navy-900">Expenses</h2>
          <p className="text-xs text-slate-500">
            Track vendor bills, GST input tax credit, receipts, and auto-posted accounting entries.
          </p>
        </div>
        {canWrite ? (
          <Button
            onClick={() => {
              setEditing(null);
              setModalOpen(true);
            }}
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            Add Expense
          </Button>
        ) : null}
      </div>

      {/* KPIs */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Card>
          <CardContent className="p-5">
            <p className="text-xs font-medium text-slate-500">Total Expenses</p>
            <p className="mt-1 text-2xl font-bold text-negative">
              {formatINR(report?.total_expenses ?? 0)}
            </p>
            <p className="mt-1 text-xs text-slate-400">
              {report?.expense_count ?? 0} active bill(s)
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <p className="text-xs font-medium text-slate-500">Paid Expenses</p>
            <p className="mt-1 text-2xl font-bold text-navy-900">
              {formatINR(report?.paid_expenses ?? 0)}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <p className="text-xs font-medium text-slate-500">Unpaid (Accounts Payable)</p>
            <p className="mt-1 text-2xl font-bold text-amber-600">
              {formatINR(report?.unpaid_expenses ?? 0)}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <p className="text-xs font-medium text-slate-500">GST Input Credit (ITC)</p>
            <p className="mt-1 text-2xl font-bold text-positive">
              {formatINR(report?.total_itc_eligible ?? 0)}
            </p>
            <p className="mt-1 text-xs text-slate-400">
              Total GST: {formatINR(report?.total_tax ?? 0)}
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Category & Monthly Charts */}
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Category-wise Expense Breakdown</CardTitle>
          </CardHeader>
          <CardContent>
            {!report || report.by_category.length === 0 ? (
              <div className="flex h-40 items-center justify-center rounded-xl border border-dashed border-slate-200 bg-surface-canvas text-xs text-slate-400">
                No expense data yet — add an expense to populate this chart.
              </div>
            ) : (
              <div className="space-y-3">
                {report.by_category.map((row, idx) => {
                  const val = toNumeric(row.total_amount);
                  const pct = Math.max(4, Math.round((val / maxCategory) * 100));
                  return (
                    <div key={row.category} className="space-y-1">
                      <div className="flex justify-between text-xs">
                        <span className="font-medium text-navy-900">
                          {row.category}{" "}
                          <span className="text-slate-400">({row.count})</span>
                        </span>
                        <span className="font-semibold text-navy-900">{formatINR(val)}</span>
                      </div>
                      <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
                        <div
                          className={`h-full rounded-full transition-all ${
                            BAR_COLORS[idx % BAR_COLORS.length]
                          }`}
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Monthly Expense Report</CardTitle>
          </CardHeader>
          <CardContent>
            {!report || report.by_month.length === 0 ? (
              <div className="flex h-40 items-center justify-center rounded-xl border border-dashed border-slate-200 bg-surface-canvas text-xs text-slate-400">
                Monthly totals will appear once expenses are recorded.
              </div>
            ) : (
              <div className="flex h-44 items-end gap-3 overflow-x-auto pt-4">
                {report.by_month.map((row) => {
                  const val = toNumeric(row.total_amount);
                  const heightPct = Math.max(8, Math.round((val / maxMonth) * 100));
                  return (
                    <div
                      key={row.month}
                      className="flex min-w-[68px] flex-1 flex-col items-center gap-1.5"
                    >
                      <span className="text-[10px] font-semibold text-navy-900">
                        {formatINR(val)}
                      </span>
                      <div className="flex h-28 w-full items-end justify-center">
                        <div
                          className="w-10 rounded-t-lg bg-navy-900 transition-all hover:bg-emerald-600"
                          style={{ height: `${heightPct}%` }}
                          title={`${row.month}: ${formatINR(val)} (${row.count} bills)`}
                        />
                      </div>
                      <span className="text-[11px] font-medium text-slate-500">{row.month}</span>
                    </div>
                  );
                })}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Search & Filters */}
      <Card>
        <CardContent className="grid gap-3 p-4 md:grid-cols-6">
          <div className="relative md:col-span-2">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search expense #, description, bill #, vendor…"
              className="h-10 w-full rounded-lg border border-slate-300 bg-white pl-9 pr-3 text-sm text-navy-900 placeholder:text-slate-400 focus:border-navy-600 focus:outline-none"
            />
          </div>
          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            aria-label="Filter by category"
            className="h-10 rounded-lg border border-slate-300 bg-white px-2 text-xs font-medium text-navy-900"
          >
            <option value="all">All Categories</option>
            {(report?.categories ?? []).map((cat) => (
              <option key={cat} value={cat}>
                {cat}
              </option>
            ))}
          </select>
          <select
            value={methodFilter}
            onChange={(e) => setMethodFilter(e.target.value as PaymentMethodType | "all")}
            aria-label="Filter by payment method"
            className="h-10 rounded-lg border border-slate-300 bg-white px-2 text-xs font-medium text-navy-900"
          >
            <option value="all">All Methods</option>
            <option value="bank_transfer">Bank Transfer</option>
            <option value="upi">UPI</option>
            <option value="card">Card</option>
            <option value="cash">Cash</option>
            <option value="other">Other</option>
          </select>
          <select
            value={archiveState}
            onChange={(e) => setArchiveState(e.target.value as "active" | "archived" | "all")}
            aria-label="Filter archive state"
            className="h-10 rounded-lg border border-slate-300 bg-white px-2 text-xs font-medium text-navy-900"
          >
            <option value="active">Active</option>
            <option value="archived">Archived</option>
            <option value="all">All</option>
          </select>
          <div className="flex gap-1.5">
            <input
              type="date"
              value={fromDate}
              onChange={(e) => setFromDate(e.target.value)}
              aria-label="From date"
              className="h-10 w-1/2 rounded-lg border border-slate-300 bg-white px-1.5 text-[11px] text-navy-900"
            />
            <input
              type="date"
              value={toDate}
              onChange={(e) => setToDate(e.target.value)}
              aria-label="To date"
              className="h-10 w-1/2 rounded-lg border border-slate-300 bg-white px-1.5 text-[11px] text-navy-900"
            />
          </div>
        </CardContent>
      </Card>

      {error ? (
        <div className="flex items-start gap-2 rounded-xl border border-negative-border bg-negative-soft p-3 text-xs text-negative">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      ) : null}

      {/* Table */}
      <Card className="overflow-hidden">
        {loading ? (
          <div className="p-10 text-center text-sm text-slate-500">Loading expenses…</div>
        ) : expenses.length === 0 ? (
          <div className="flex flex-col items-center justify-center p-12 text-center">
            <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-navy-50 text-navy-800">
              <Receipt className="h-6 w-6" aria-hidden="true" />
            </div>
            <h3 className="text-base font-semibold text-navy-900">No expenses found</h3>
            <p className="mt-1 max-w-md text-xs text-slate-500">
              Record your business bills with optional GST and receipt attachments to keep your books accurate.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[860px] text-left text-sm">
              <thead className="border-b border-slate-200 bg-surface-canvas text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-5 py-3">Expense #</th>
                  <th className="px-4 py-3">Date</th>
                  <th className="px-4 py-3">Description / Category</th>
                  <th className="px-4 py-3">Vendor</th>
                  <th className="px-4 py-3 text-right">GST</th>
                  <th className="px-4 py-3 text-right">Total</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Receipt</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {expenses.map((exp) => (
                  <tr key={exp.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3.5 font-mono text-xs font-semibold text-navy-900">
                      {exp.expense_number || exp.id.slice(0, 8)}
                    </td>
                    <td className="px-4 py-3.5 text-xs text-slate-600">{exp.expense_date}</td>
                    <td className="px-4 py-3.5">
                      <p className="text-xs font-semibold text-navy-900">{exp.description}</p>
                      <p className="text-[11px] text-slate-500">
                        {exp.category}
                        {exp.is_cogs ? " · COGS" : ""}
                      </p>
                    </td>
                    <td className="px-4 py-3.5 text-xs text-slate-700">
                      {exp.vendor_name || "—"}
                    </td>
                    <td className="px-4 py-3.5 text-right text-xs text-slate-600">
                      {formatINR(exp.tax_amount)}
                      {exp.is_itc_eligible && toNumeric(exp.tax_amount) > 0 ? (
                        <span className="block text-[10px] font-medium text-positive">ITC</span>
                      ) : null}
                    </td>
                    <td
                      className={`px-4 py-3.5 text-right text-xs font-bold ${
                        exp.is_archived ? "text-slate-400 line-through" : "text-negative"
                      }`}
                    >
                      {formatINR(exp.total_amount)}
                    </td>
                    <td className="px-4 py-3.5">
                      <Badge
                        variant={
                          exp.is_archived
                            ? "neutral"
                            : exp.status === "paid"
                            ? "positive"
                            : "warning"
                        }
                      >
                        {exp.is_archived ? "Archived" : exp.status}
                      </Badge>
                    </td>
                    <td className="px-4 py-3.5">
                      {exp.receipts.length > 0 ? (
                        <a
                          href={getExpenseReceiptUrl(businessId, exp.id, exp.receipts[0].id)}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 text-xs font-medium text-navy-800 hover:underline"
                        >
                          <Paperclip className="h-3.5 w-3.5" aria-hidden="true" />
                          {exp.receipts.length}
                        </a>
                      ) : (
                        <span className="text-xs text-slate-400">—</span>
                      )}
                    </td>
                    <td className="px-5 py-3.5">
                      <div className="flex items-center justify-end gap-1.5">
                        {canWrite && !exp.is_archived && exp.status !== "paid" ? (
                          <button
                            type="button"
                            onClick={() => void handleMarkPaid(exp)}
                            title="Mark Paid"
                            aria-label={`Mark ${exp.expense_number} paid`}
                            className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-positive hover:bg-positive-soft"
                          >
                            <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                          </button>
                        ) : null}
                        {canWrite && !exp.is_archived ? (
                          <button
                            type="button"
                            onClick={() => {
                              setEditing(exp);
                              setModalOpen(true);
                            }}
                            title="Edit / Correct"
                            aria-label={`Edit ${exp.expense_number}`}
                            className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-500 hover:bg-slate-100 hover:text-navy-900"
                          >
                            <Pencil className="h-4 w-4" aria-hidden="true" />
                          </button>
                        ) : null}
                        {canArchive && !exp.is_archived ? (
                          <button
                            type="button"
                            onClick={() => {
                              setArchiveTarget(exp);
                              setArchiveReason("");
                            }}
                            title="Archive & Reverse"
                            aria-label={`Archive ${exp.expense_number}`}
                            className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-400 hover:bg-negative-soft hover:text-negative"
                          >
                            <Archive className="h-4 w-4" aria-hidden="true" />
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

      {/* Archive Modal */}
      {archiveTarget ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-navy-950/60 p-4 backdrop-blur-[1px]"
          role="dialog"
          aria-modal="true"
          aria-label="Archive Expense"
        >
          <div className="w-full max-w-md space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-elevated">
            <h3 className="text-base font-bold text-navy-900">
              Archive {archiveTarget.expense_number || "Expense"}
            </h3>
            <p className="text-xs text-slate-600">
              This will archive the expense of{" "}
              <strong>{formatINR(archiveTarget.total_amount)}</strong>, reverse its posted
              double-entry journal entries, and log an audit record.
            </p>
            <textarea
              rows={2}
              value={archiveReason}
              onChange={(e) => setArchiveReason(e.target.value)}
              placeholder="Reason for archiving / reversing…"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-navy-600 focus:outline-none"
            />
            <div className="flex justify-end gap-2">
              <Button variant="outline" size="sm" onClick={() => setArchiveTarget(null)}>
                Cancel
              </Button>
              <Button
                size="sm"
                className="bg-negative hover:bg-red-700"
                disabled={archiveBusy}
                onClick={() => void handleConfirmArchive()}
              >
                {archiveBusy ? "Archiving…" : "Confirm Archive"}
              </Button>
            </div>
          </div>
        </div>
      ) : null}

      <ExpenseFormModal
        businessId={businessId}
        vendors={vendors}
        expense={editing}
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        onSaved={() => void loadData()}
        onVendorAdded={(v) => setVendors((prev) => [...prev, v])}
      />
    </div>
  );
}
