"use client";

import { useEffect, useState, type FormEvent } from "react";
import { AlertCircle, Plus, Upload, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  ApiError,
  apiCreateExpense,
  apiCreateVendor,
  apiUpdateExpense,
  apiUploadExpenseReceipt,
  type ExpenseRecord,
  type PaymentMethodType,
  type VendorSummary,
} from "@/lib/api";
import { formatINR, round2, toNumeric } from "@/lib/currency";
import { GST_RATE_OPTIONS } from "@/lib/gst-states";

const DEFAULT_CATEGORIES = [
  "Software & Subscriptions",
  "Cost of Goods Sold",
  "Office & Rent",
  "Marketing & Advertising",
  "Travel & Meals",
  "Professional & Legal Fees",
  "Utilities & Internet",
  "Salaries & Contractors",
  "General Operating Expenses",
];

export interface ExpenseFormModalProps {
  businessId: string;
  vendors: VendorSummary[];
  expense?: ExpenseRecord | null;
  open: boolean;
  onClose: () => void;
  onSaved: () => void;
  onVendorAdded: (vendor: VendorSummary) => void;
}

export function ExpenseFormModal({
  businessId,
  vendors,
  expense,
  open,
  onClose,
  onSaved,
  onVendorAdded,
}: ExpenseFormModalProps) {
  const isEdit = Boolean(expense);
  const today = new Date().toISOString().slice(0, 10);

  const [expenseDate, setExpenseDate] = useState(today);
  const [category, setCategory] = useState(DEFAULT_CATEGORIES[0]);
  const [description, setDescription] = useState("");
  const [vendorId, setVendorId] = useState("");
  const [billNumber, setBillNumber] = useState("");
  const [amount, setAmount] = useState("");
  const [taxRate, setTaxRate] = useState("18");
  const [isInterState, setIsInterState] = useState(false);
  const [isItcEligible, setIsItcEligible] = useState(true);
  const [isCogs, setIsCogs] = useState(false);
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethodType>("bank_transfer");
  const [status, setStatus] = useState<"recorded" | "paid">("paid");
  const [notes, setNotes] = useState("");
  const [correctionReason, setCorrectionReason] = useState("");
  const [receiptFile, setReceiptFile] = useState<File | null>(null);

  const [showNewVendor, setShowNewVendor] = useState(false);
  const [newVendorName, setNewVendorName] = useState("");
  const [newVendorGstin, setNewVendorGstin] = useState("");
  const [vendorBusy, setVendorBusy] = useState(false);

  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    if (expense) {
      setExpenseDate(expense.expense_date);
      setCategory(expense.category);
      setDescription(expense.description);
      setVendorId(expense.vendor_id ?? "");
      setBillNumber(expense.bill_number ?? "");
      setAmount(String(toNumeric(expense.amount)));
      const inferredRate =
        toNumeric(expense.amount) > 0
          ? round2((toNumeric(expense.tax_amount) * 100) / toNumeric(expense.amount))
          : 0;
      setTaxRate(String(inferredRate));
      setIsInterState(toNumeric(expense.igst_amount) > 0);
      setIsItcEligible(expense.is_itc_eligible);
      setIsCogs(expense.is_cogs);
      setPaymentMethod(expense.payment_method ?? "bank_transfer");
      setNotes(expense.notes ?? "");
      setCorrectionReason("Expense correction");
    } else {
      setExpenseDate(today);
      setCategory(DEFAULT_CATEGORIES[0]);
      setDescription("");
      setVendorId("");
      setBillNumber("");
      setAmount("");
      setTaxRate("18");
      setIsInterState(false);
      setIsItcEligible(true);
      setIsCogs(false);
      setPaymentMethod("bank_transfer");
      setStatus("paid");
      setNotes("");
      setCorrectionReason("");
    }
    setReceiptFile(null);
    setShowNewVendor(false);
    setNewVendorName("");
    setNewVendorGstin("");
    setError(null);
  }, [open, expense, today]);

  if (!open) return null;

  const baseNum = Math.max(0, round2(toNumeric(amount)));
  const taxNum = round2((baseNum * Math.max(0, toNumeric(taxRate))) / 100);
  const totalNum = round2(baseNum + taxNum);

  const handleQuickAddVendor = async () => {
    if (newVendorName.trim().length < 2) {
      setError("Vendor name must be at least 2 characters.");
      return;
    }
    setVendorBusy(true);
    setError(null);
    try {
      const created = await apiCreateVendor(businessId, {
        name: newVendorName.trim(),
        gstin: newVendorGstin.trim() || null,
      });
      onVendorAdded(created);
      setVendorId(created.id);
      setShowNewVendor(false);
      setNewVendorName("");
      setNewVendorGstin("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not add vendor.");
    } finally {
      setVendorBusy(false);
    }
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);

    if (description.trim().length < 2) {
      setError("Description must be at least 2 characters.");
      return;
    }
    if (baseNum <= 0) {
      setError("Expense amount must be greater than zero.");
      return;
    }
    if (isEdit && correctionReason.trim().length < 2) {
      setError("Please provide a short reason for this expense correction.");
      return;
    }

    setSaving(true);
    try {
      const saved = expense
        ? await apiUpdateExpense(businessId, expense.id, {
            expense_date: expenseDate,
            category,
            description: description.trim(),
            vendor_id: vendorId || null,
            bill_number: billNumber.trim() || null,
            amount: baseNum.toFixed(2),
            tax_rate: String(toNumeric(taxRate)),
            is_inter_state: isInterState,
            is_itc_eligible: isItcEligible,
            is_cogs: isCogs,
            payment_method: paymentMethod,
            notes: notes.trim() || null,
            correction_reason: correctionReason.trim(),
          })
        : await apiCreateExpense(businessId, {
            expense_date: expenseDate,
            category,
            description: description.trim(),
            vendor_id: vendorId || null,
            bill_number: billNumber.trim() || null,
            amount: baseNum.toFixed(2),
            tax_rate: String(toNumeric(taxRate)),
            is_inter_state: isInterState,
            is_itc_eligible: isItcEligible,
            is_cogs: isCogs,
            payment_method: paymentMethod,
            status,
            notes: notes.trim() || null,
          });

      if (receiptFile) {
        await apiUploadExpenseReceipt(businessId, saved.id, receiptFile);
      }

      onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save expense.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-navy-950/60 p-4 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-label={isEdit ? "Edit Expense" : "Add Expense"}
    >
      <div className="max-h-[92vh] w-full max-w-2xl overflow-y-auto rounded-2xl border border-slate-200 bg-white shadow-elevated">
        <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
          <div>
            <h2 className="text-lg font-bold text-navy-900">
              {isEdit ? `Edit / Correct ${expense?.expense_number ?? "Expense"}` : "Add Expense"}
            </h2>
            <p className="text-xs text-slate-500">
              Automatically posts balanced double-entry journal entries in Bookkeeping.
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

          <div className="grid gap-4 sm:grid-cols-2">
            <Input
              id="exp-date"
              label="Expense Date *"
              type="date"
              value={expenseDate}
              onChange={(e) => setExpenseDate(e.target.value)}
              required
            />
            <div className="flex flex-col gap-1.5">
              <label htmlFor="exp-cat" className="text-xs font-medium text-navy-900">
                Category *
              </label>
              <select
                id="exp-cat"
                value={category}
                onChange={(e) => {
                  const val = e.target.value;
                  setCategory(val);
                  if (val === "Cost of Goods Sold") setIsCogs(true);
                }}
                className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm text-navy-900 focus:border-navy-600 focus:outline-none"
              >
                {DEFAULT_CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>

            <div className="sm:col-span-2">
              <Input
                id="exp-desc"
                label="Description *"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="AWS Cloud hosting / Office internet bill"
                required
              />
            </div>

            <div className="flex flex-col gap-1.5">
              <div className="flex items-center justify-between">
                <label htmlFor="exp-vendor" className="text-xs font-medium text-navy-900">
                  Vendor (optional)
                </label>
                <button
                  type="button"
                  onClick={() => setShowNewVendor((prev) => !prev)}
                  className="inline-flex items-center gap-0.5 text-[11px] font-semibold text-navy-700 hover:underline"
                >
                  <Plus className="h-3 w-3" aria-hidden="true" />
                  New Vendor
                </button>
              </div>
              <select
                id="exp-vendor"
                value={vendorId}
                onChange={(e) => setVendorId(e.target.value)}
                className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm text-navy-900 focus:border-navy-600 focus:outline-none"
              >
                <option value="">No vendor selected</option>
                {vendors.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.name}
                    {v.gstin ? ` (${v.gstin})` : ""}
                  </option>
                ))}
              </select>
            </div>

            <Input
              id="exp-bill"
              label="Vendor Bill / Invoice #"
              value={billNumber}
              onChange={(e) => setBillNumber(e.target.value)}
              placeholder="BILL-1024"
            />
          </div>

          {showNewVendor ? (
            <div className="rounded-xl border border-navy-100 bg-navy-50 p-3.5 space-y-3">
              <p className="text-xs font-semibold text-navy-900">Quick-Add Vendor</p>
              <div className="grid gap-3 sm:grid-cols-2">
                <Input
                  id="new-vendor-name"
                  label="Vendor Name *"
                  value={newVendorName}
                  onChange={(e) => setNewVendorName(e.target.value)}
                  placeholder="Cloud Hosting India Pvt Ltd"
                />
                <Input
                  id="new-vendor-gstin"
                  label="GSTIN (optional)"
                  value={newVendorGstin}
                  onChange={(e) => setNewVendorGstin(e.target.value.toUpperCase())}
                  maxLength={15}
                  placeholder="27AAPFU0939F1ZV"
                />
              </div>
              <div className="flex gap-2">
                <Button
                  type="button"
                  size="sm"
                  disabled={vendorBusy}
                  onClick={() => void handleQuickAddVendor()}
                >
                  {vendorBusy ? "Adding…" : "Save Vendor"}
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  onClick={() => setShowNewVendor(false)}
                >
                  Cancel
                </Button>
              </div>
            </div>
          ) : null}

          <div className="grid gap-4 sm:grid-cols-3">
            <Input
              id="exp-amount"
              label="Base Amount (INR) *"
              type="number"
              step="0.01"
              min="0.01"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              required
            />
            <div className="flex flex-col gap-1.5">
              <label htmlFor="exp-gst" className="text-xs font-medium text-navy-900">
                GST Rate %
              </label>
              <select
                id="exp-gst"
                value={taxRate}
                onChange={(e) => setTaxRate(e.target.value)}
                className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm text-navy-900 focus:border-navy-600 focus:outline-none"
              >
                {GST_RATE_OPTIONS.map((rate) => (
                  <option key={rate} value={String(rate)}>
                    {rate}%
                  </option>
                ))}
              </select>
            </div>
            <div className="flex flex-col justify-center rounded-xl border border-slate-200 bg-surface-canvas px-3 py-2">
              <span className="text-[10px] uppercase tracking-wider text-slate-500">
                Total (incl. GST {formatINR(taxNum)})
              </span>
              <span className="text-base font-bold text-navy-900">{formatINR(totalNum)}</span>
            </div>
          </div>

          <div className="flex flex-wrap gap-5 text-xs text-slate-700">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={isItcEligible}
                onChange={(e) => setIsItcEligible(e.target.checked)}
                className="rounded border-slate-300"
              />
              GST Input Tax Credit (ITC) eligible
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={isInterState}
                onChange={(e) => setIsInterState(e.target.checked)}
                className="rounded border-slate-300"
              />
              Inter-state (IGST)
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={isCogs}
                onChange={(e) => setIsCogs(e.target.checked)}
                className="rounded border-slate-300"
              />
              Direct Cost / COGS
            </label>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="flex flex-col gap-1.5">
              <label htmlFor="exp-method" className="text-xs font-medium text-navy-900">
                Payment Method
              </label>
              <select
                id="exp-method"
                value={paymentMethod}
                onChange={(e) => setPaymentMethod(e.target.value as PaymentMethodType)}
                className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm text-navy-900 focus:border-navy-600 focus:outline-none"
              >
                <option value="bank_transfer">Bank Transfer</option>
                <option value="upi">UPI</option>
                <option value="card">Card</option>
                <option value="cash">Cash</option>
                <option value="other">Other</option>
              </select>
            </div>
            {!isEdit ? (
              <div className="flex flex-col gap-1.5">
                <label htmlFor="exp-status" className="text-xs font-medium text-navy-900">
                  Payment Status
                </label>
                <select
                  id="exp-status"
                  value={status}
                  onChange={(e) => setStatus(e.target.value as "recorded" | "paid")}
                  className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm text-navy-900 focus:border-navy-600 focus:outline-none"
                >
                  <option value="paid">Paid Immediately</option>
                  <option value="recorded">Unpaid (Accounts Payable)</option>
                </select>
              </div>
            ) : (
              <Input
                id="exp-reason"
                label="Correction Reason (audit log) *"
                value={correctionReason}
                onChange={(e) => setCorrectionReason(e.target.value)}
                placeholder="e.g., Adjusted GST amount per vendor bill"
                required
              />
            )}
          </div>

          <div className="flex flex-col gap-1.5">
            <label htmlFor="exp-receipt" className="text-xs font-medium text-navy-900">
              Attach Receipt (PDF, PNG, JPG, WEBP — max 10 MB)
            </label>
            <label
              htmlFor="exp-receipt"
              className="flex cursor-pointer items-center justify-between gap-3 rounded-xl border border-dashed border-slate-300 bg-surface-canvas px-4 py-3 text-xs text-slate-600 hover:border-navy-400"
            >
              <span className="flex items-center gap-2 truncate">
                <Upload className="h-4 w-4 shrink-0 text-navy-600" aria-hidden="true" />
                {receiptFile ? receiptFile.name : "Click to attach receipt file (optional)"}
              </span>
              <input
                id="exp-receipt"
                type="file"
                accept=".pdf,image/png,image/jpeg,image/webp"
                className="sr-only"
                onChange={(e) => setReceiptFile(e.target.files?.[0] ?? null)}
              />
            </label>
          </div>

          <div className="flex flex-col gap-1.5">
            <label htmlFor="exp-notes" className="text-xs font-medium text-navy-900">
              Notes
            </label>
            <textarea
              id="exp-notes"
              rows={2}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-navy-900 focus:border-navy-600 focus:outline-none"
            />
          </div>

          <div className="flex justify-end gap-2.5 border-t border-slate-200 pt-4">
            <Button type="button" variant="outline" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={saving}>
              {saving ? "Saving…" : isEdit ? "Save Correction" : "Record Expense"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
