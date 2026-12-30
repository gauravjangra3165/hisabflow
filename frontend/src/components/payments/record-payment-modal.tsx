"use client";

import { useEffect, useState, type FormEvent } from "react";
import { AlertCircle, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  ApiError,
  apiRecordPayment,
  type PaymentMethodType,
  type PaymentRecord,
} from "@/lib/api";
import { formatINR, round2, toNumeric } from "@/lib/currency";

export interface PayableInvoiceOption {
  id: string;
  invoice_number: string;
  customer_name: string;
  balance_due: string;
}

export interface RecordPaymentModalProps {
  businessId: string;
  open: boolean;
  onClose: () => void;
  onRecorded: (payment: PaymentRecord) => void;
  invoices: PayableInvoiceOption[];
  preselectedInvoiceId?: string;
}

const PAYMENT_METHODS: Array<{ value: PaymentMethodType; label: string }> = [
  { value: "upi", label: "UPI" },
  { value: "bank_transfer", label: "Bank Transfer" },
  { value: "cash", label: "Cash" },
  { value: "card", label: "Card" },
  { value: "neft", label: "NEFT" },
  { value: "rtgs", label: "RTGS" },
  { value: "imps", label: "IMPS" },
  { value: "cheque", label: "Cheque" },
  { value: "other", label: "Other" },
];

function createIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `pay-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`;
}

export function RecordPaymentModal({
  businessId,
  open,
  onClose,
  onRecorded,
  invoices,
  preselectedInvoiceId,
}: RecordPaymentModalProps) {
  const today = new Date().toISOString().slice(0, 10);
  const [invoiceId, setInvoiceId] = useState("");
  const [amount, setAmount] = useState("");
  const [paymentDate, setPaymentDate] = useState(today);
  const [method, setMethod] = useState<PaymentMethodType>("upi");
  const [referenceNumber, setReferenceNumber] = useState("");
  const [notes, setNotes] = useState("");
  const [idempotencyKey, setIdempotencyKey] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    const chosenId = preselectedInvoiceId || invoices[0]?.id || "";
    const chosen = invoices.find((i) => i.id === chosenId);
    setInvoiceId(chosenId);
    setAmount(chosen ? String(round2(toNumeric(chosen.balance_due))) : "");
    setPaymentDate(today);
    setMethod("upi");
    setReferenceNumber("");
    setNotes("");
    setIdempotencyKey(createIdempotencyKey());
    setError(null);
  }, [open, preselectedInvoiceId, invoices, today]);

  if (!open) return null;

  const selectedInvoice = invoices.find((i) => i.id === invoiceId);
  const maxBalance = selectedInvoice ? round2(toNumeric(selectedInvoice.balance_due)) : 0;

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);

    if (!invoiceId) {
      setError("Please select an invoice.");
      return;
    }
    const amt = round2(toNumeric(amount));
    if (amt <= 0) {
      setError("Payment amount must be greater than zero.");
      return;
    }
    if (maxBalance > 0 && amt > maxBalance) {
      setError(`Amount exceeds remaining balance (${formatINR(maxBalance)}).`);
      return;
    }

    setSaving(true);
    try {
      const record = await apiRecordPayment(businessId, {
        invoice_id: invoiceId,
        amount: amt.toFixed(2),
        payment_date: paymentDate,
        method,
        reference_number: referenceNumber.trim() || null,
        notes: notes.trim() || null,
        idempotency_key: idempotencyKey || createIdempotencyKey(),
      });
      onRecorded(record);
      onClose();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to record payment.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-navy-950/60 p-4 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-label="Record Payment"
    >
      <div className="max-h-[92vh] w-full max-w-lg overflow-y-auto rounded-2xl border border-slate-200 bg-white shadow-elevated">
        <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
          <div>
            <h2 className="text-lg font-bold text-navy-900">Record Payment</h2>
            <p className="text-xs text-slate-500">
              Automatically updates invoice balance, status, ledger transaction, and receipt.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-400 hover:bg-slate-100 hover:text-navy-900"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4 p-6">
          {error ? (
            <div className="flex items-start gap-2 rounded-xl border border-negative-border bg-negative-soft p-3 text-xs text-negative">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{error}</span>
            </div>
          ) : null}

          <div className="flex flex-col gap-1.5">
            <label htmlFor="pay-invoice" className="text-xs font-medium text-navy-900">
              Invoice *
            </label>
            <select
              id="pay-invoice"
              value={invoiceId}
              onChange={(e) => {
                const next = e.target.value;
                setInvoiceId(next);
                const found = invoices.find((i) => i.id === next);
                if (found) setAmount(String(round2(toNumeric(found.balance_due))));
              }}
              disabled={Boolean(preselectedInvoiceId)}
              required
              className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm text-navy-900 focus:border-navy-600 focus:outline-none disabled:bg-slate-50"
            >
              <option value="">Select outstanding invoice…</option>
              {invoices.map((inv) => (
                <option key={inv.id} value={inv.id}>
                  {inv.invoice_number} — {inv.customer_name} (Due {formatINR(inv.balance_due)})
                </option>
              ))}
            </select>
          </div>

          {selectedInvoice ? (
            <div className="flex items-center justify-between rounded-xl border border-navy-100 bg-navy-50 px-4 py-2.5 text-xs">
              <span className="text-slate-600">Remaining Balance</span>
              <div className="flex items-center gap-2">
                <span className="font-bold text-navy-900">{formatINR(maxBalance)}</span>
                <button
                  type="button"
                  onClick={() => setAmount(String(round2(maxBalance / 2)))}
                  className="rounded border border-navy-200 bg-white px-2 py-0.5 text-[11px] font-medium text-navy-800 hover:bg-slate-50"
                >
                  50%
                </button>
                <button
                  type="button"
                  onClick={() => setAmount(String(maxBalance))}
                  className="rounded border border-navy-200 bg-white px-2 py-0.5 text-[11px] font-medium text-navy-800 hover:bg-slate-50"
                >
                  Full
                </button>
              </div>
            </div>
          ) : null}

          <div className="grid gap-4 sm:grid-cols-2">
            <Input
              id="pay-amount"
              label="Amount Received (INR) *"
              type="number"
              step="0.01"
              min="0.01"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              required
            />
            <Input
              id="pay-date"
              label="Payment Date *"
              type="date"
              value={paymentDate}
              onChange={(e) => setPaymentDate(e.target.value)}
              required
            />
            <div className="flex flex-col gap-1.5">
              <label htmlFor="pay-method" className="text-xs font-medium text-navy-900">
                Payment Method *
              </label>
              <select
                id="pay-method"
                value={method}
                onChange={(e) => setMethod(e.target.value as PaymentMethodType)}
                className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm text-navy-900 focus:border-navy-600 focus:outline-none"
              >
                {PAYMENT_METHODS.map((m) => (
                  <option key={m.value} value={m.value}>
                    {m.label}
                  </option>
                ))}
              </select>
            </div>
            <Input
              id="pay-ref"
              label="Reference / UTR #"
              value={referenceNumber}
              onChange={(e) => setReferenceNumber(e.target.value)}
              placeholder="UPI ref or txn ID"
            />
          </div>

          <div className="flex flex-col gap-1.5">
            <label htmlFor="pay-notes" className="text-xs font-medium text-navy-900">
              Notes
            </label>
            <textarea
              id="pay-notes"
              rows={2}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Optional payment remarks…"
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-navy-900 focus:border-navy-600 focus:outline-none focus:ring-2 focus:ring-navy-100"
            />
          </div>

          <div className="flex justify-end gap-2.5 border-t border-slate-200 pt-4">
            <Button type="button" variant="outline" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={saving || !invoiceId}>
              {saving ? "Recording…" : "Record Payment"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
