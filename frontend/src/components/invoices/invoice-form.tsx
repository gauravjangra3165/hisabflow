"use client";

import { useEffect, useMemo, useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AlertCircle, ArrowLeft, Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  ApiError,
  apiCreateInvoice,
  apiGetNextInvoiceNumber,
  apiListCustomers,
  apiUpdateInvoice,
  type CustomerSummary,
  type InvoiceDetail,
} from "@/lib/api";
import { formatINR, round2, toNumeric } from "@/lib/currency";
import { GST_RATE_OPTIONS, INDIAN_GST_STATES } from "@/lib/gst-states";

interface EditableLineItem {
  key: string;
  description: string;
  hsn_sac_code: string;
  quantity: string;
  unit_price: string;
  discount_amount: string;
  tax_rate: string;
}

const PAYMENT_TERM_PRESETS = [
  { label: "Due on Receipt", days: 0, text: "Payment due upon receipt of invoice." },
  { label: "Net 7", days: 7, text: "Payment due within 7 days of invoice date." },
  { label: "Net 15", days: 15, text: "Payment due within 15 days of invoice date." },
  { label: "Net 30", days: 30, text: "Payment due within 30 days of invoice date." },
  { label: "Net 45", days: 45, text: "Payment due within 45 days of invoice date." },
];

function addDays(dateStr: string, days: number): string {
  const dt = new Date(`${dateStr}T00:00:00`);
  if (Number.isNaN(dt.getTime())) return dateStr;
  dt.setDate(dt.getDate() + days);
  return dt.toISOString().slice(0, 10);
}

function makeEmptyLine(): EditableLineItem {
  return {
    key: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    description: "",
    hsn_sac_code: "",
    quantity: "1",
    unit_price: "",
    discount_amount: "0",
    tax_rate: "18",
  };
}

export interface InvoiceFormProps {
  businessId: string;
  initialCustomerId?: string;
  existingInvoice?: InvoiceDetail;
  businessStateCode?: string | null;
}

export function InvoiceForm({
  businessId,
  initialCustomerId,
  existingInvoice,
  businessStateCode,
}: InvoiceFormProps) {
  const router = useRouter();
  const isEdit = Boolean(existingInvoice);
  const today = new Date().toISOString().slice(0, 10);

  const [customers, setCustomers] = useState<CustomerSummary[]>([]);
  const [loadingInit, setLoadingInit] = useState(true);

  const [customerId, setCustomerId] = useState(
    existingInvoice?.customer_id ?? initialCustomerId ?? ""
  );
  const [invoiceNumber, setInvoiceNumber] = useState(existingInvoice?.invoice_number ?? "");
  const [issueDate, setIssueDate] = useState(existingInvoice?.issue_date ?? today);
  const [dueDate, setDueDate] = useState(
    existingInvoice?.due_date ?? addDays(today, 15)
  );
  const [placeOfSupply, setPlaceOfSupply] = useState(
    existingInvoice?.place_of_supply ?? ""
  );
  const [invoiceDiscount, setInvoiceDiscount] = useState(() => {
    if (!existingInvoice) return "0";
    const lineDisc = existingInvoice.items.reduce(
      (sum, item) => sum + toNumeric(item.discount_amount),
      0
    );
    return String(round2(Math.max(0, toNumeric(existingInvoice.discount_amount) - lineDisc)));
  });
  const [notes, setNotes] = useState(existingInvoice?.notes ?? "");
  const [terms, setTerms] = useState(
    existingInvoice?.terms ?? "Payment due within 15 days of invoice date."
  );
  const [items, setItems] = useState<EditableLineItem[]>(() => {
    if (existingInvoice && existingInvoice.items.length > 0) {
      return existingInvoice.items.map((item) => ({
        key: item.id,
        description: item.description,
        hsn_sac_code: item.hsn_sac_code ?? "",
        quantity: String(toNumeric(item.quantity)),
        unit_price: String(toNumeric(item.unit_price)),
        discount_amount: String(toNumeric(item.discount_amount)),
        tax_rate: String(toNumeric(item.tax_rate)),
      }));
    }
    return [makeEmptyLine()];
  });

  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState<"draft" | "sent" | null>(null);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const custList = await apiListCustomers(businessId, { status: "active" });
        if (!active) return;
        setCustomers(custList);
        if (!existingInvoice) {
          const nextNum = await apiGetNextInvoiceNumber(businessId);
          if (!active) return;
          setInvoiceNumber(nextNum);
        }
      } catch (err) {
        if (active) {
          setError(err instanceof ApiError ? err.message : "Failed to load invoice form data.");
        }
      } finally {
        if (active) setLoadingInit(false);
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, [businessId, existingInvoice]);

  const selectedCustomer = customers.find((c) => c.id === customerId);
  const effectivePos =
    placeOfSupply || selectedCustomer?.state_code || selectedCustomer?.gstin?.slice(0, 2) || "";
  const isInterState =
    Boolean(businessStateCode && effectivePos && businessStateCode !== effectivePos);

  const preview = useMemo(() => {
    let grossSubtotal = 0;
    let lineDiscountTotal = 0;
    const lineNets: number[] = [];

    for (const item of items) {
      const qty = toNumeric(item.quantity);
      const rate = toNumeric(item.unit_price);
      const disc = toNumeric(item.discount_amount);
      const gross = round2(Math.max(0, qty) * Math.max(0, rate));
      const net = Math.max(0, round2(gross - Math.max(0, disc)));
      grossSubtotal += gross;
      lineDiscountTotal += Math.min(gross, Math.max(0, disc));
      lineNets.push(net);
    }

    const netBeforeInvDisc = round2(lineNets.reduce((a, b) => a + b, 0));
    const invDisc = Math.min(netBeforeInvDisc, Math.max(0, toNumeric(invoiceDiscount)));

    let taxTotal = 0;
    let remainingDisc = invDisc;
    const positiveIndices = lineNets
      .map((val, idx) => (val > 0 ? idx : -1))
      .filter((idx) => idx >= 0);

    const lineTaxes = lineNets.map(() => 0);
    positiveIndices.forEach((idx, posIdx) => {
      const share =
        posIdx === positiveIndices.length - 1
          ? remainingDisc
          : round2((lineNets[idx] / netBeforeInvDisc) * invDisc);
      const clampedShare = Math.min(share, lineNets[idx], remainingDisc);
      remainingDisc = round2(remainingDisc - clampedShare);
      const taxable = round2(lineNets[idx] - clampedShare);
      const taxRate = Math.max(0, toNumeric(items[idx].tax_rate));
      const lineTax = round2((taxable * taxRate) / 100);
      lineTaxes[idx] = lineTax;
      taxTotal += lineTax;
    });

    taxTotal = round2(taxTotal);
    const cgst = isInterState ? 0 : round2(taxTotal / 2);
    const sgst = isInterState ? 0 : round2(taxTotal - cgst);
    const igst = isInterState ? taxTotal : 0;
    const totalDiscount = round2(lineDiscountTotal + invDisc);
    const grandTotal = round2(grossSubtotal - totalDiscount + taxTotal);

    return {
      grossSubtotal: round2(grossSubtotal),
      totalDiscount,
      taxableAmount: round2(grossSubtotal - totalDiscount),
      cgst,
      sgst,
      igst,
      taxTotal,
      grandTotal,
      lineNets,
      lineTaxes,
    };
  }, [items, invoiceDiscount, isInterState]);

  const updateLine = (key: string, field: keyof EditableLineItem, value: string) => {
    setItems((prev) =>
      prev.map((row) => (row.key === key ? { ...row, [field]: value } : row))
    );
  };

  const submitInvoice = async (targetStatus: "draft" | "sent") => {
    setError(null);

    if (!customerId) {
      setError("Please select a customer.");
      return;
    }
    if (!issueDate) {
      setError("Please choose an issue date.");
      return;
    }
    if (dueDate && dueDate < issueDate) {
      setError("Due date cannot be earlier than the issue date.");
      return;
    }

    for (let i = 0; i < items.length; i++) {
      const row = items[i];
      if (!row.description.trim()) {
        setError(`Line item ${i + 1}: description is required.`);
        return;
      }
      if (toNumeric(row.quantity) <= 0) {
        setError(`Line item ${i + 1}: quantity must be greater than zero.`);
        return;
      }
      if (toNumeric(row.unit_price) < 0) {
        setError(`Line item ${i + 1}: unit price cannot be negative.`);
        return;
      }
      if (toNumeric(row.discount_amount) < 0) {
        setError(`Line item ${i + 1}: discount cannot be negative.`);
        return;
      }
    }

    if (toNumeric(invoiceDiscount) < 0) {
      setError("Invoice discount cannot be negative.");
      return;
    }

    const payloadItems = items.map((row) => ({
      description: row.description.trim(),
      hsn_sac_code: row.hsn_sac_code.trim() || null,
      quantity: String(toNumeric(row.quantity)),
      unit_price: String(toNumeric(row.unit_price)),
      discount_amount: String(toNumeric(row.discount_amount) || 0),
      tax_rate: String(toNumeric(row.tax_rate) || 0),
    }));

    setSubmitting(targetStatus);
    try {
      const result = existingInvoice
        ? await apiUpdateInvoice(businessId, existingInvoice.id, {
            customer_id: customerId,
            invoice_number: invoiceNumber.trim() || null,
            issue_date: issueDate,
            due_date: dueDate || null,
            place_of_supply: placeOfSupply || null,
            discount_amount: String(toNumeric(invoiceDiscount) || 0),
            notes: notes.trim() || null,
            terms: terms.trim() || null,
            items: payloadItems,
          })
        : await apiCreateInvoice(businessId, {
            customer_id: customerId,
            invoice_number: invoiceNumber.trim() || null,
            issue_date: issueDate,
            due_date: dueDate || null,
            place_of_supply: placeOfSupply || null,
            discount_amount: String(toNumeric(invoiceDiscount) || 0),
            notes: notes.trim() || null,
            terms: terms.trim() || null,
            status: targetStatus,
            items: payloadItems,
          });
      router.push(`/invoices/${result.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save invoice.");
    } finally {
      setSubmitting(null);
    }
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void submitInvoice("draft");
  };

  if (loadingInit) {
    return <Card className="p-10 text-center text-sm text-slate-500">Preparing invoice builder…</Card>;
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-6" noValidate>
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <Link
            href={existingInvoice ? `/invoices/${existingInvoice.id}` : "/invoices"}
            className="mb-1 inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-navy-900"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            {existingInvoice ? "Back to Invoice" : "Back to Invoices"}
          </Link>
          <h2 className="text-2xl font-bold tracking-tight text-navy-900">
            {isEdit ? `Edit Draft ${existingInvoice?.invoice_number}` : "Create New Invoice"}
          </h2>
          <p className="text-xs text-slate-500">
            Backend recalculates all discounts, CGST/SGST/IGST, and final totals using exact Decimal precision.
          </p>
        </div>
      </div>

      {error ? (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-xl border border-negative-border bg-negative-soft p-3 text-xs text-negative"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      ) : null}

      {customers.length === 0 ? (
        <Card className="border-amber-200 bg-amber-50 p-5 text-sm text-amber-800">
          You don&apos;t have any active customers yet.{" "}
          <Link href="/customers" className="font-semibold underline">
            Add a customer first →
          </Link>
        </Card>
      ) : null}

      <div className="grid gap-6 xl:grid-cols-3">
        {/* Main Builder Area */}
        <div className="space-y-6 xl:col-span-2">
          <Card>
            <CardHeader>
              <CardTitle>Invoice Details</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-4 sm:grid-cols-2">
              <div className="flex flex-col gap-1.5 sm:col-span-2">
                <label htmlFor="inv-customer" className="text-xs font-medium text-navy-900">
                  Customer *
                </label>
                <select
                  id="inv-customer"
                  value={customerId}
                  onChange={(e) => {
                    const nextId = e.target.value;
                    setCustomerId(nextId);
                    const picked = customers.find((c) => c.id === nextId);
                    if (picked?.state_code && !placeOfSupply) {
                      setPlaceOfSupply(picked.state_code);
                    }
                  }}
                  required
                  className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm text-navy-900 focus:border-navy-600 focus:outline-none focus:ring-2 focus:ring-navy-100"
                >
                  <option value="">Select a customer…</option>
                  {customers.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                      {c.gstin ? ` (${c.gstin})` : ""}
                    </option>
                  ))}
                </select>
              </div>

              <Input
                id="inv-number"
                label="Invoice Number *"
                value={invoiceNumber}
                onChange={(e) => setInvoiceNumber(e.target.value)}
                placeholder="INV-2026-0001"
                required
              />

              <div className="flex flex-col gap-1.5">
                <label htmlFor="inv-pos" className="text-xs font-medium text-navy-900">
                  Place of Supply (GST State)
                </label>
                <select
                  id="inv-pos"
                  value={placeOfSupply}
                  onChange={(e) => setPlaceOfSupply(e.target.value)}
                  className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm text-navy-900 focus:border-navy-600 focus:outline-none focus:ring-2 focus:ring-navy-100"
                >
                  <option value="">Auto (customer state)</option>
                  {INDIAN_GST_STATES.map((st) => (
                    <option key={st.code} value={st.code}>
                      {st.code} — {st.name}
                    </option>
                  ))}
                </select>
              </div>

              <Input
                id="inv-issue-date"
                label="Issue Date *"
                type="date"
                value={issueDate}
                onChange={(e) => setIssueDate(e.target.value)}
                required
              />

              <Input
                id="inv-due-date"
                label="Due Date"
                type="date"
                value={dueDate}
                onChange={(e) => setDueDate(e.target.value)}
              />

              <div className="sm:col-span-2">
                <p className="mb-1.5 text-xs font-medium text-navy-900">Quick Payment Terms</p>
                <div className="flex flex-wrap gap-1.5">
                  {PAYMENT_TERM_PRESETS.map((preset) => (
                    <button
                      key={preset.label}
                      type="button"
                      onClick={() => {
                        setDueDate(addDays(issueDate, preset.days));
                        setTerms(preset.text);
                      }}
                      className="rounded-full border border-slate-200 bg-surface-canvas px-3 py-1 text-xs font-medium text-navy-800 transition-colors hover:border-navy-400 hover:bg-navy-50"
                    >
                      {preset.label}
                    </button>
                  ))}
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Line Items */}
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle>Products &amp; Services</CardTitle>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={() => setItems((prev) => [...prev, makeEmptyLine()])}
              >
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                Add line item
              </Button>
            </CardHeader>
            <CardContent className="space-y-4">
              {items.map((item, index) => {
                const lineTotal = round2(
                  (preview.lineNets[index] ?? 0) + (preview.lineTaxes[index] ?? 0)
                );
                return (
                  <div
                    key={item.key}
                    className="rounded-xl border border-slate-200 bg-surface-canvas p-4 space-y-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-navy-800">
                        Item #{index + 1}
                      </span>
                      <div className="flex items-center gap-3">
                        <span className="text-xs font-semibold text-navy-900">
                          {formatINR(lineTotal)}
                        </span>
                        {items.length > 1 ? (
                          <button
                            type="button"
                            onClick={() =>
                              setItems((prev) => prev.filter((r) => r.key !== item.key))
                            }
                            aria-label={`Remove item ${index + 1}`}
                            className="inline-flex h-7 w-7 items-center justify-center rounded-lg text-slate-400 hover:bg-negative-soft hover:text-negative"
                          >
                            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                          </button>
                        ) : null}
                      </div>
                    </div>

                    <div className="grid gap-3 sm:grid-cols-6">
                      <div className="sm:col-span-4">
                        <Input
                          id={`item-desc-${item.key}`}
                          label="Description *"
                          value={item.description}
                          onChange={(e) => updateLine(item.key, "description", e.target.value)}
                          placeholder="Website design retainer / Consulting"
                          required
                        />
                      </div>
                      <div className="sm:col-span-2">
                        <Input
                          id={`item-hsn-${item.key}`}
                          label="HSN / SAC"
                          value={item.hsn_sac_code}
                          onChange={(e) => updateLine(item.key, "hsn_sac_code", e.target.value)}
                          placeholder="998314"
                        />
                      </div>
                      <div className="sm:col-span-1">
                        <Input
                          id={`item-qty-${item.key}`}
                          label="Qty *"
                          type="number"
                          step="0.001"
                          min="0.001"
                          value={item.quantity}
                          onChange={(e) => updateLine(item.key, "quantity", e.target.value)}
                          required
                        />
                      </div>
                      <div className="sm:col-span-2">
                        <Input
                          id={`item-price-${item.key}`}
                          label="Unit Price (₹) *"
                          type="number"
                          step="0.01"
                          min="0"
                          value={item.unit_price}
                          onChange={(e) => updateLine(item.key, "unit_price", e.target.value)}
                          placeholder="10000.00"
                          required
                        />
                      </div>
                      <div className="sm:col-span-2">
                        <Input
                          id={`item-disc-${item.key}`}
                          label="Discount (₹)"
                          type="number"
                          step="0.01"
                          min="0"
                          value={item.discount_amount}
                          onChange={(e) =>
                            updateLine(item.key, "discount_amount", e.target.value)
                          }
                        />
                      </div>
                      <div className="flex flex-col gap-1.5 sm:col-span-1">
                        <label
                          htmlFor={`item-gst-${item.key}`}
                          className="text-xs font-medium text-navy-900"
                        >
                          GST %
                        </label>
                        <select
                          id={`item-gst-${item.key}`}
                          value={item.tax_rate}
                          onChange={(e) => updateLine(item.key, "tax_rate", e.target.value)}
                          className="h-10 rounded-lg border border-slate-300 bg-white px-2 text-sm text-navy-900 focus:border-navy-600 focus:outline-none"
                        >
                          {GST_RATE_OPTIONS.map((rate) => (
                            <option key={rate} value={String(rate)}>
                              {rate}%
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>
                  </div>
                );
              })}
            </CardContent>
          </Card>

          {/* Notes & Terms */}
          <Card>
            <CardHeader>
              <CardTitle>Notes &amp; Payment Terms</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-4 sm:grid-cols-2">
              <div className="flex flex-col gap-1.5">
                <label htmlFor="inv-notes" className="text-xs font-medium text-navy-900">
                  Invoice Notes
                </label>
                <textarea
                  id="inv-notes"
                  rows={3}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="Bank / UPI details or thank-you note…"
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-navy-900 focus:border-navy-600 focus:outline-none focus:ring-2 focus:ring-navy-100"
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <label htmlFor="inv-terms" className="text-xs font-medium text-navy-900">
                  Payment Terms
                </label>
                <textarea
                  id="inv-terms"
                  rows={3}
                  value={terms}
                  onChange={(e) => setTerms(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-navy-900 focus:border-navy-600 focus:outline-none focus:ring-2 focus:ring-navy-100"
                />
              </div>
            </CardContent>
          </Card>
        </div>

        {/* Sticky Live Calculation Preview */}
        <div className="xl:col-span-1">
          <Card className="sticky top-24">
            <CardHeader className="border-b border-slate-100">
              <CardTitle>Calculation Preview</CardTitle>
              <p className="text-[11px] text-slate-500">
                {isInterState
                  ? "Inter-state supply (IGST)"
                  : "Intra-state supply (CGST + SGST)"}
                {" · Verified server-side"}
              </p>
            </CardHeader>
            <CardContent className="space-y-4 pt-4">
              <Input
                id="inv-discount"
                label="Invoice-level Discount (₹)"
                type="number"
                step="0.01"
                min="0"
                value={invoiceDiscount}
                onChange={(e) => setInvoiceDiscount(e.target.value)}
              />

              <dl className="space-y-2.5 text-sm">
                <div className="flex justify-between text-slate-600">
                  <dt>Gross Subtotal</dt>
                  <dd className="font-medium text-navy-900">
                    {formatINR(preview.grossSubtotal)}
                  </dd>
                </div>
                <div className="flex justify-between text-slate-600">
                  <dt>Total Discount</dt>
                  <dd className="font-medium text-negative">
                    - {formatINR(preview.totalDiscount)}
                  </dd>
                </div>
                <div className="flex justify-between border-t border-slate-100 pt-2 text-slate-600">
                  <dt>Taxable Value</dt>
                  <dd className="font-medium text-navy-900">
                    {formatINR(preview.taxableAmount)}
                  </dd>
                </div>
                {isInterState ? (
                  <div className="flex justify-between text-slate-600">
                    <dt>IGST</dt>
                    <dd className="font-medium text-navy-900">{formatINR(preview.igst)}</dd>
                  </div>
                ) : (
                  <>
                    <div className="flex justify-between text-slate-600">
                      <dt>CGST</dt>
                      <dd className="font-medium text-navy-900">{formatINR(preview.cgst)}</dd>
                    </div>
                    <div className="flex justify-between text-slate-600">
                      <dt>SGST</dt>
                      <dd className="font-medium text-navy-900">{formatINR(preview.sgst)}</dd>
                    </div>
                  </>
                )}
                <div className="flex items-center justify-between rounded-xl bg-navy-900 p-4 text-white">
                  <dt className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                    Total Payable
                  </dt>
                  <dd className="text-xl font-bold text-emerald-300">
                    {formatINR(preview.grandTotal)}
                  </dd>
                </div>
              </dl>

              <div className="space-y-2 pt-2">
                <Button
                  type="submit"
                  size="lg"
                  className="w-full"
                  disabled={submitting !== null || customers.length === 0}
                >
                  {submitting === "draft"
                    ? "Saving…"
                    : isEdit
                    ? "Save Draft Changes"
                    : "Save as Draft"}
                </Button>

                {!isEdit ? (
                  <Button
                    type="button"
                    variant="secondary"
                    size="lg"
                    className="w-full"
                    disabled={submitting !== null || customers.length === 0}
                    onClick={() => void submitInvoice("sent")}
                  >
                    {submitting === "sent" ? "Creating…" : "Save & Mark as Sent"}
                  </Button>
                ) : null}
              </div>
            </CardContent>
          </Card>
        </div>
      </div>
    </form>
  );
}
