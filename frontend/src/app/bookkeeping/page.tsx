"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Plus,
  RotateCcw,
  Scale,
  Trash2,
  X,
} from "lucide-react";
import { useAuth } from "@/components/auth/auth-context";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  ApiError,
  apiCreateAccount,
  apiCreateJournalEntry,
  apiGetBookkeepingSummary,
  apiGetCustomerBalances,
  apiGetGeneralLedger,
  apiGetSubLedger,
  apiGetVendorBalances,
  apiListJournalEntries,
  apiReverseJournalEntry,
  type AccountTypeValue,
  type FinancialSummary,
  type GeneralLedgerRow,
  type JournalEntryRecord,
  type LedgerRecordRow,
  type PartyBalanceRow,
} from "@/lib/api";
import { formatINR, round2, toNumeric } from "@/lib/currency";

type TabKey = "accounts" | "journal" | "gl" | "ledgers" | "balances";
type SubLedgerType = "sales" | "purchases" | "expenses" | "payments";

export default function BookkeepingPage() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id ?? null;
  const role = activeBusiness?.role ?? "viewer";
  const canEditAccounting = role === "owner" || role === "admin" || role === "accountant";

  const [tab, setTab] = useState<TabKey>("accounts");
  const [subLedgerType, setSubLedgerType] = useState<SubLedgerType>("sales");
  const [glAccountFilter, setGlAccountFilter] = useState("");

  const [summary, setSummary] = useState<FinancialSummary | null>(null);
  const [journals, setJournals] = useState<JournalEntryRecord[]>([]);
  const [glRows, setGlRows] = useState<GeneralLedgerRow[]>([]);
  const [subRows, setSubRows] = useState<LedgerRecordRow[]>([]);
  const [customerBalances, setCustomerBalances] = useState<PartyBalanceRow[]>([]);
  const [vendorBalances, setVendorBalances] = useState<PartyBalanceRow[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // New Account modal
  const [acctModalOpen, setAcctModalOpen] = useState(false);
  const [acctCode, setAcctCode] = useState("");
  const [acctName, setAcctName] = useState("");
  const [acctType, setAcctType] = useState<AccountTypeValue>("expense");
  const [acctSaving, setAcctSaving] = useState(false);

  // New Manual Journal Entry modal
  const [jeModalOpen, setJeModalOpen] = useState(false);
  const [jeDate, setJeDate] = useState(new Date().toISOString().slice(0, 10));
  const [jeDesc, setJeDesc] = useState("");
  const [jeLines, setJeLines] = useState<
    Array<{ key: string; account_id: string; debit: string; credit: string }>
  >([
    { key: "l1", account_id: "", debit: "", credit: "" },
    { key: "l2", account_id: "", debit: "", credit: "" },
  ]);
  const [jeSaving, setJeSaving] = useState(false);

  // Reverse modal
  const [reverseTarget, setReverseTarget] = useState<JournalEntryRecord | null>(null);
  const [reverseReason, setReverseReason] = useState("");
  const [reverseBusy, setReverseBusy] = useState(false);

  const loadAll = useCallback(async () => {
    if (!businessId) return;
    setLoading(true);
    setError(null);
    try {
      const [sumData, jeList, glList, subList, custBal, vendBal] = await Promise.all([
        apiGetBookkeepingSummary(businessId),
        apiListJournalEntries(businessId),
        apiGetGeneralLedger(businessId, { account_id: glAccountFilter || undefined }),
        apiGetSubLedger(businessId, subLedgerType),
        apiGetCustomerBalances(businessId),
        apiGetVendorBalances(businessId),
      ]);
      setSummary(sumData);
      setJournals(jeList);
      setGlRows(glList);
      setSubRows(subList);
      setCustomerBalances(custBal);
      setVendorBalances(vendBal);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load bookkeeping data.");
    } finally {
      setLoading(false);
    }
  }, [businessId, glAccountFilter, subLedgerType]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleCreateAccount = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!businessId) return;
    setAcctSaving(true);
    setError(null);
    try {
      await apiCreateAccount(businessId, {
        code: acctCode.trim(),
        name: acctName.trim(),
        account_type: acctType,
      });
      setAcctModalOpen(false);
      setAcctCode("");
      setAcctName("");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create account.");
    } finally {
      setAcctSaving(false);
    }
  };

  const jeDebitTotal = round2(jeLines.reduce((sum, l) => sum + Math.max(0, toNumeric(l.debit)), 0));
  const jeCreditTotal = round2(
    jeLines.reduce((sum, l) => sum + Math.max(0, toNumeric(l.credit)), 0)
  );
  const jeBalanced = jeDebitTotal > 0 && jeDebitTotal === jeCreditTotal;

  const handleCreateJournal = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!businessId) return;
    if (!jeBalanced) {
      setError("Total debits must equal total credits and be greater than zero.");
      return;
    }
    setJeSaving(true);
    setError(null);
    try {
      await apiCreateJournalEntry(businessId, {
        entry_date: jeDate,
        description: jeDesc.trim(),
        lines: jeLines.map((l) => ({
          account_id: l.account_id,
          debit: toNumeric(l.debit).toFixed(2),
          credit: toNumeric(l.credit).toFixed(2),
        })),
      });
      setJeModalOpen(false);
      setJeDesc("");
      setJeLines([
        { key: "l1", account_id: "", debit: "", credit: "" },
        { key: "l2", account_id: "", debit: "", credit: "" },
      ]);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not post journal entry.");
    } finally {
      setJeSaving(false);
    }
  };

  const handleReverse = async () => {
    if (!businessId || !reverseTarget || reverseReason.trim().length < 3) return;
    setReverseBusy(true);
    setError(null);
    try {
      await apiReverseJournalEntry(businessId, reverseTarget.id, reverseReason.trim());
      setReverseTarget(null);
      setReverseReason("");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to reverse journal entry.");
    } finally {
      setReverseBusy(false);
    }
  };

  if (!businessId) {
    return (
      <Card className="p-8 text-center text-sm text-slate-500">
        Select or create a business workspace to access bookkeeping.
      </Card>
    );
  }

  const netProfit = toNumeric(summary?.net_profit ?? 0);
  const grossProfit = toNumeric(summary?.gross_profit ?? 0);
  const accounts = summary?.account_balances ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-navy-900">Bookkeeping</h2>
          <p className="text-xs text-slate-500">
            Double-entry general ledger, chart of accounts, sub-ledgers, and P&amp;L reports.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant={summary?.is_balanced ? "positive" : "negative"}>
            <Scale className="h-3.5 w-3.5" aria-hidden="true" />
            {summary?.is_balanced ? "Trial Balance Balanced" : "Check Balance"}
          </Badge>
          {canEditAccounting ? (
            <>
              <Button variant="outline" size="sm" onClick={() => setAcctModalOpen(true)}>
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                Add Account
              </Button>
              <Button size="sm" onClick={() => setJeModalOpen(true)}>
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                Journal Entry
              </Button>
            </>
          ) : null}
        </div>
      </div>

      {/* P&L KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        <Card>
          <CardContent className="p-4">
            <p className="text-[11px] font-medium text-slate-500">Revenue</p>
            <p className="mt-1 text-lg font-bold text-positive">
              {formatINR(summary?.revenue ?? 0)}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-[11px] font-medium text-slate-500">COGS (Direct)</p>
            <p className="mt-1 text-lg font-bold text-navy-900">
              {formatINR(summary?.cogs ?? 0)}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-[11px] font-medium text-slate-500">Gross Profit</p>
            <p
              className={`mt-1 text-lg font-bold ${
                grossProfit >= 0 ? "text-positive" : "text-negative"
              }`}
            >
              {formatINR(grossProfit)}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-[11px] font-medium text-slate-500">Total Expenses</p>
            <p className="mt-1 text-lg font-bold text-negative">
              {formatINR(summary?.total_expenses ?? 0)}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-[11px] font-medium text-slate-500">Monthly Expenses</p>
            <p className="mt-1 text-lg font-bold text-navy-900">
              {formatINR(summary?.monthly_expenses ?? 0)}
            </p>
          </CardContent>
        </Card>
        <Card className="border-navy-900 bg-navy-900 text-white">
          <CardContent className="p-4">
            <p className="text-[11px] font-medium text-slate-300">Net Profit</p>
            <p
              className={`mt-1 text-lg font-bold ${
                netProfit >= 0 ? "text-emerald-300" : "text-red-300"
              }`}
            >
              {formatINR(netProfit)}
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2">
        {(
          [
            { key: "accounts", label: `Chart of Accounts (${accounts.length})` },
            { key: "journal", label: `Journal Entries (${journals.length})` },
            { key: "gl", label: `General Ledger (${glRows.length})` },
            { key: "ledgers", label: "Sub-Ledgers" },
            { key: "balances", label: "Customer & Vendor Balances" },
          ] as Array<{ key: TabKey; label: string }>
        ).map((item) => (
          <button
            key={item.key}
            type="button"
            onClick={() => setTab(item.key)}
            className={`rounded-full border px-4 py-1.5 text-xs font-semibold transition-colors ${
              tab === item.key
                ? "border-navy-900 bg-navy-900 text-white"
                : "border-slate-200 bg-white text-slate-600 hover:text-navy-900"
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>

      {error ? (
        <div className="flex items-start gap-2 rounded-xl border border-negative-border bg-negative-soft p-3 text-xs text-negative">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      ) : null}

      {loading ? (
        <Card className="p-10 text-center text-sm text-slate-500">Loading ledger…</Card>
      ) : tab === "accounts" ? (
        <Card className="overflow-hidden">
          <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3 text-xs text-slate-600">
            <span>
              Trial Balance — Total Debits:{" "}
              <strong className="text-navy-900">
                {formatINR(summary?.trial_balance_debits ?? 0)}
              </strong>{" "}
              | Total Credits:{" "}
              <strong className="text-navy-900">
                {formatINR(summary?.trial_balance_credits ?? 0)}
              </strong>
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] text-left text-sm">
              <thead className="border-b border-slate-200 bg-surface-canvas text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-5 py-3">Code</th>
                  <th className="px-4 py-3">Account Name</th>
                  <th className="px-4 py-3">Type</th>
                  <th className="px-4 py-3 text-right">Total Debit</th>
                  <th className="px-4 py-3 text-right">Total Credit</th>
                  <th className="px-5 py-3 text-right">Balance</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {accounts.map((acct) => (
                  <tr key={acct.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3 font-mono text-xs font-semibold text-navy-900">
                      {acct.code}
                    </td>
                    <td className="px-4 py-3 text-xs font-medium text-navy-900">{acct.name}</td>
                    <td className="px-4 py-3">
                      <Badge variant="navy" className="capitalize">
                        {acct.account_type}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 text-right text-xs text-slate-600">
                      {formatINR(acct.total_debit)}
                    </td>
                    <td className="px-4 py-3 text-right text-xs text-slate-600">
                      {formatINR(acct.total_credit)}
                    </td>
                    <td className="px-5 py-3 text-right text-xs font-bold text-navy-900">
                      {formatINR(acct.balance)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      ) : tab === "journal" ? (
        <div className="space-y-4">
          {journals.length === 0 ? (
            <Card className="p-10 text-center text-sm text-slate-500">
              No journal entries posted yet. Finalizing an invoice, recording a payment, or adding
              an expense automatically creates balanced journal entries here.
            </Card>
          ) : (
            journals.map((je) => (
              <Card key={je.id} className="overflow-hidden">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 bg-surface-canvas px-5 py-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-bold text-navy-900">
                      {je.entry_number}
                    </span>
                    <span className="text-xs text-slate-500">{je.entry_date}</span>
                    <Badge variant={je.status === "voided" ? "negative" : "positive"}>
                      {je.status}
                    </Badge>
                    {je.source_type ? (
                      <Badge variant="neutral" className="capitalize">
                        {je.source_type.replace("_", " ")}
                      </Badge>
                    ) : null}
                  </div>
                  {canEditAccounting && je.status === "posted" && je.source_type !== "reversal" ? (
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => {
                        setReverseTarget(je);
                        setReverseReason("");
                      }}
                    >
                      <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                      Reverse
                    </Button>
                  ) : null}
                </div>
                <div className="px-5 py-3">
                  <p className="mb-2 text-xs font-medium text-navy-900">{je.description}</p>
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[520px] text-left text-xs">
                      <thead className="border-b border-slate-100 text-[10px] uppercase tracking-wider text-slate-400">
                        <tr>
                          <th className="py-1.5">Account</th>
                          <th className="py-1.5 text-right">Debit</th>
                          <th className="py-1.5 text-right">Credit</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-50">
                        {je.lines.map((line) => (
                          <tr key={line.id}>
                            <td className="py-1.5 text-navy-900">
                              <span className="font-mono text-slate-500">{line.account_code}</span>{" "}
                              {line.account_name}
                            </td>
                            <td className="py-1.5 text-right font-medium text-navy-900">
                              {toNumeric(line.debit) > 0 ? formatINR(line.debit) : "—"}
                            </td>
                            <td className="py-1.5 text-right font-medium text-navy-900">
                              {toNumeric(line.credit) > 0 ? formatINR(line.credit) : "—"}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </Card>
            ))
          )}
        </div>
      ) : tab === "gl" ? (
        <Card className="overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 p-4">
            <p className="text-xs font-semibold text-navy-900">General Ledger</p>
            <select
              value={glAccountFilter}
              onChange={(e) => setGlAccountFilter(e.target.value)}
              aria-label="Filter general ledger by account"
              className="h-9 rounded-lg border border-slate-300 bg-white px-3 text-xs font-medium text-navy-900"
            >
              <option value="">All Accounts</option>
              {accounts.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.code} — {a.name}
                </option>
              ))}
            </select>
          </div>
          {glRows.length === 0 ? (
            <div className="p-10 text-center text-sm text-slate-500">No ledger postings yet.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[780px] text-left text-xs">
                <thead className="border-b border-slate-200 bg-surface-canvas text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Date</th>
                    <th className="px-3 py-3">Entry #</th>
                    <th className="px-3 py-3">Account</th>
                    <th className="px-3 py-3">Description</th>
                    <th className="px-3 py-3 text-right">Debit</th>
                    <th className="px-3 py-3 text-right">Credit</th>
                    <th className="px-4 py-3 text-right">Running Bal</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {glRows.map((row, idx) => (
                    <tr key={`${row.entry_id}-${idx}`}>
                      <td className="px-4 py-2.5 text-slate-600">{row.entry_date}</td>
                      <td className="px-3 py-2.5 font-mono text-navy-900">{row.entry_number}</td>
                      <td className="px-3 py-2.5 font-medium text-navy-900">
                        {row.account_code} {row.account_name}
                      </td>
                      <td className="px-3 py-2.5 text-slate-600">{row.description}</td>
                      <td className="px-3 py-2.5 text-right text-navy-900">
                        {toNumeric(row.debit) > 0 ? formatINR(row.debit) : "—"}
                      </td>
                      <td className="px-3 py-2.5 text-right text-navy-900">
                        {toNumeric(row.credit) > 0 ? formatINR(row.credit) : "—"}
                      </td>
                      <td className="px-4 py-2.5 text-right font-semibold text-navy-900">
                        {formatINR(row.running_balance)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      ) : tab === "ledgers" ? (
        <Card className="overflow-hidden">
          <div className="flex flex-wrap gap-2 border-b border-slate-200 p-4">
            {(["sales", "purchases", "expenses", "payments"] as SubLedgerType[]).map((lt) => (
              <button
                key={lt}
                type="button"
                onClick={() => setSubLedgerType(lt)}
                className={`rounded-lg border px-3 py-1.5 text-xs font-semibold capitalize ${
                  subLedgerType === lt
                    ? "border-navy-900 bg-navy-900 text-white"
                    : "border-slate-200 bg-white text-slate-600 hover:text-navy-900"
                }`}
              >
                {lt} Ledger
              </button>
            ))}
          </div>
          {subRows.length === 0 ? (
            <div className="p-10 text-center text-sm text-slate-500">
              No entries in the {subLedgerType} ledger yet.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[700px] text-left text-xs">
                <thead className="border-b border-slate-200 bg-surface-canvas text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  <tr>
                    <th className="px-5 py-3">Date</th>
                    <th className="px-4 py-3">Reference</th>
                    <th className="px-4 py-3">Party</th>
                    <th className="px-4 py-3">Details</th>
                    <th className="px-4 py-3 text-right">Taxable</th>
                    <th className="px-4 py-3 text-right">GST</th>
                    <th className="px-4 py-3 text-right">Total</th>
                    <th className="px-5 py-3 text-right">Balance</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {subRows.map((row) => (
                    <tr key={row.record_id}>
                      <td className="px-5 py-2.5 text-slate-600">{row.record_date}</td>
                      <td className="px-4 py-2.5 font-mono font-semibold text-navy-900">
                        {row.reference}
                      </td>
                      <td className="px-4 py-2.5 text-slate-700">{row.party_name || "—"}</td>
                      <td className="px-4 py-2.5 capitalize text-slate-600">
                        {row.category_or_status}
                      </td>
                      <td className="px-4 py-2.5 text-right">{formatINR(row.amount)}</td>
                      <td className="px-4 py-2.5 text-right">{formatINR(row.tax_amount)}</td>
                      <td className="px-4 py-2.5 text-right font-semibold text-navy-900">
                        {formatINR(row.total_amount)}
                      </td>
                      <td className="px-5 py-2.5 text-right font-semibold text-negative">
                        {formatINR(row.paid_or_balance)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card className="overflow-hidden">
            <CardHeader>
              <CardTitle>Customer Balances (Receivables)</CardTitle>
            </CardHeader>
            {customerBalances.length === 0 ? (
              <CardContent className="pb-8 text-xs text-slate-500">
                No finalized customer invoices yet.
              </CardContent>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-y border-slate-200 bg-surface-canvas uppercase text-slate-500">
                    <tr>
                      <th className="px-5 py-2.5">Customer</th>
                      <th className="px-3 py-2.5 text-right">Billed</th>
                      <th className="px-3 py-2.5 text-right">Paid</th>
                      <th className="px-5 py-2.5 text-right">Due</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {customerBalances.map((r) => (
                      <tr key={r.party_id}>
                        <td className="px-5 py-2.5 font-medium text-navy-900">{r.name}</td>
                        <td className="px-3 py-2.5 text-right">{formatINR(r.total_billed)}</td>
                        <td className="px-3 py-2.5 text-right text-positive">
                          {formatINR(r.total_settled)}
                        </td>
                        <td className="px-5 py-2.5 text-right font-bold text-negative">
                          {formatINR(r.balance)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>

          <Card className="overflow-hidden">
            <CardHeader>
              <CardTitle>Vendor Balances (Payables)</CardTitle>
            </CardHeader>
            {vendorBalances.length === 0 ? (
              <CardContent className="pb-8 text-xs text-slate-500">
                No vendor-linked expenses recorded yet.
              </CardContent>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-y border-slate-200 bg-surface-canvas uppercase text-slate-500">
                    <tr>
                      <th className="px-5 py-2.5">Vendor</th>
                      <th className="px-3 py-2.5 text-right">Billed</th>
                      <th className="px-3 py-2.5 text-right">Paid</th>
                      <th className="px-5 py-2.5 text-right">Payable</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {vendorBalances.map((r) => (
                      <tr key={r.party_id}>
                        <td className="px-5 py-2.5 font-medium text-navy-900">{r.name}</td>
                        <td className="px-3 py-2.5 text-right">{formatINR(r.total_billed)}</td>
                        <td className="px-3 py-2.5 text-right text-positive">
                          {formatINR(r.total_settled)}
                        </td>
                        <td className="px-5 py-2.5 text-right font-bold text-negative">
                          {formatINR(r.balance)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      )}

      {/* Add Account Modal */}
      {acctModalOpen ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-navy-950/60 p-4 backdrop-blur-[1px]"
          role="dialog"
          aria-modal="true"
        >
          <form
            onSubmit={(e) => void handleCreateAccount(e)}
            className="w-full max-w-md space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-elevated"
          >
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-navy-900">Add Custom Account</h3>
              <button type="button" onClick={() => setAcctModalOpen(false)}>
                <X className="h-4 w-4 text-slate-400" />
              </button>
            </div>
            <Input
              id="acct-code"
              label="Account Code *"
              value={acctCode}
              onChange={(e) => setAcctCode(e.target.value)}
              placeholder="5800"
              required
            />
            <Input
              id="acct-name"
              label="Account Name *"
              value={acctName}
              onChange={(e) => setAcctName(e.target.value)}
              placeholder="Equipment Depreciation"
              required
            />
            <div className="flex flex-col gap-1.5">
              <label htmlFor="acct-type" className="text-xs font-medium text-navy-900">
                Account Type *
              </label>
              <select
                id="acct-type"
                value={acctType}
                onChange={(e) => setAcctType(e.target.value as AccountTypeValue)}
                className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm text-navy-900"
              >
                <option value="asset">Asset</option>
                <option value="liability">Liability</option>
                <option value="equity">Equity</option>
                <option value="revenue">Revenue</option>
                <option value="expense">Expense</option>
              </select>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="outline" size="sm" onClick={() => setAcctModalOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" size="sm" disabled={acctSaving}>
                {acctSaving ? "Creating…" : "Create Account"}
              </Button>
            </div>
          </form>
        </div>
      ) : null}

      {/* Manual Journal Entry Modal */}
      {jeModalOpen ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-navy-950/60 p-4 backdrop-blur-[1px]"
          role="dialog"
          aria-modal="true"
        >
          <form
            onSubmit={(e) => void handleCreateJournal(e)}
            className="max-h-[92vh] w-full max-w-2xl space-y-4 overflow-y-auto rounded-2xl border border-slate-200 bg-white p-6 shadow-elevated"
          >
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-navy-900">New Double-Entry Journal</h3>
              <button type="button" onClick={() => setJeModalOpen(false)}>
                <X className="h-4 w-4 text-slate-400" />
              </button>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <Input
                id="je-date"
                label="Entry Date *"
                type="date"
                value={jeDate}
                onChange={(e) => setJeDate(e.target.value)}
                required
              />
              <Input
                id="je-desc"
                label="Description *"
                value={jeDesc}
                onChange={(e) => setJeDesc(e.target.value)}
                placeholder="Owner capital infusion"
                required
              />
            </div>

            <div className="space-y-2">
              {jeLines.map((line, idx) => (
                <div key={line.key} className="grid grid-cols-12 items-end gap-2">
                  <div className="col-span-6">
                    <select
                      value={line.account_id}
                      onChange={(e) =>
                        setJeLines((prev) =>
                          prev.map((r) =>
                            r.key === line.key ? { ...r, account_id: e.target.value } : r
                          )
                        )
                      }
                      required
                      className="h-10 w-full rounded-lg border border-slate-300 bg-white px-2 text-xs text-navy-900"
                    >
                      <option value="">Select account…</option>
                      {accounts.map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.code} — {a.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="col-span-2">
                    <input
                      type="number"
                      step="0.01"
                      min="0"
                      placeholder="Debit"
                      value={line.debit}
                      onChange={(e) =>
                        setJeLines((prev) =>
                          prev.map((r) =>
                            r.key === line.key ? { ...r, debit: e.target.value, credit: "" } : r
                          )
                        )
                      }
                      className="h-10 w-full rounded-lg border border-slate-300 px-2 text-xs"
                    />
                  </div>
                  <div className="col-span-3">
                    <input
                      type="number"
                      step="0.01"
                      min="0"
                      placeholder="Credit"
                      value={line.credit}
                      onChange={(e) =>
                        setJeLines((prev) =>
                          prev.map((r) =>
                            r.key === line.key ? { ...r, credit: e.target.value, debit: "" } : r
                          )
                        )
                      }
                      className="h-10 w-full rounded-lg border border-slate-300 px-2 text-xs"
                    />
                  </div>
                  <div className="col-span-1 flex justify-end">
                    {jeLines.length > 2 ? (
                      <button
                        type="button"
                        onClick={() => setJeLines((prev) => prev.filter((r) => r.key !== line.key))}
                        className="p-2 text-slate-400 hover:text-negative"
                        aria-label={`Remove line ${idx + 1}`}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    ) : null}
                  </div>
                </div>
              ))}
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() =>
                  setJeLines((prev) => [
                    ...prev,
                    { key: `l-${Date.now()}`, account_id: "", debit: "", credit: "" },
                  ])
                }
              >
                <Plus className="h-3.5 w-3.5" /> Add line
              </Button>
            </div>

            <div className="flex items-center justify-between rounded-xl bg-surface-canvas px-4 py-2.5 text-xs">
              <span>
                Debits: <strong>{formatINR(jeDebitTotal)}</strong> | Credits:{" "}
                <strong>{formatINR(jeCreditTotal)}</strong>
              </span>
              {jeBalanced ? (
                <span className="flex items-center gap-1 font-semibold text-positive">
                  <CheckCircle2 className="h-3.5 w-3.5" /> Balanced
                </span>
              ) : (
                <span className="font-semibold text-negative">Unbalanced</span>
              )}
            </div>

            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" size="sm" onClick={() => setJeModalOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" size="sm" disabled={!jeBalanced || jeSaving}>
                {jeSaving ? "Posting…" : "Post Entry"}
              </Button>
            </div>
          </form>
        </div>
      ) : null}

      {/* Reverse Entry Modal */}
      {reverseTarget ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-navy-950/60 p-4 backdrop-blur-[1px]"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-elevated">
            <h3 className="text-base font-bold text-navy-900">
              Reverse {reverseTarget.entry_number}
            </h3>
            <p className="text-xs text-slate-600">
              Creates a compensating journal entry swapping debits and credits to preserve the
              audit trail.
            </p>
            <textarea
              rows={2}
              value={reverseReason}
              onChange={(e) => setReverseReason(e.target.value)}
              placeholder="Reason for reversal…"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <div className="flex justify-end gap-2">
              <Button variant="outline" size="sm" onClick={() => setReverseTarget(null)}>
                Cancel
              </Button>
              <Button
                size="sm"
                className="bg-negative hover:bg-red-700"
                disabled={reverseBusy || reverseReason.trim().length < 3}
                onClick={() => void handleReverse()}
              >
                {reverseBusy ? "Reversing…" : "Confirm Reversal"}
              </Button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
