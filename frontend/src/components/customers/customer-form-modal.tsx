"use client";

import { useEffect, useState, type FormEvent } from "react";
import { AlertCircle, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  ApiError,
  apiCreateCustomer,
  apiUpdateCustomer,
  type CustomerSummary,
} from "@/lib/api";
import { INDIAN_GST_STATES } from "@/lib/gst-states";

export interface CustomerFormModalProps {
  businessId: string;
  customer?: CustomerSummary | null;
  open: boolean;
  onClose: () => void;
  onSaved: (customer: CustomerSummary) => void;
}

export function CustomerFormModal({
  businessId,
  customer,
  open,
  onClose,
  onSaved,
}: CustomerFormModalProps) {
  const isEdit = Boolean(customer);
  const [name, setName] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [gstin, setGstin] = useState("");
  const [stateCode, setStateCode] = useState("");
  const [billingAddress, setBillingAddress] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    setName(customer?.name ?? "");
    setCompanyName(customer?.company_name ?? "");
    setEmail(customer?.email ?? "");
    setPhone(customer?.phone ?? "");
    setGstin(customer?.gstin ?? "");
    setStateCode(customer?.state_code ?? "");
    setBillingAddress(customer?.billing_address ?? "");
    setNotes(customer?.notes ?? "");
    setError(null);
  }, [open, customer]);

  if (!open) return null;

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);

    if (name.trim().length < 2) {
      setError("Customer name must be at least 2 characters.");
      return;
    }

    const cleanGstin = gstin.trim().toUpperCase();
    if (cleanGstin && cleanGstin.length !== 15) {
      setError("GSTIN must be 15 characters long (or leave blank).");
      return;
    }

    const payload = {
      name: name.trim(),
      company_name: companyName.trim() || null,
      email: email.trim() || null,
      phone: phone.trim() || null,
      gstin: cleanGstin || null,
      state_code: stateCode || (cleanGstin.length >= 2 ? cleanGstin.slice(0, 2) : null),
      billing_address: billingAddress.trim() || null,
      notes: notes.trim() || null,
    };

    setSaving(true);
    try {
      const saved = customer
        ? await apiUpdateCustomer(businessId, customer.id, payload)
        : await apiCreateCustomer(businessId, payload);
      onSaved(saved);
      onClose();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not save customer.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-navy-950/60 p-4 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-label={isEdit ? "Edit Customer" : "Add Customer"}
    >
      <div className="max-h-[92vh] w-full max-w-2xl overflow-y-auto rounded-2xl border border-slate-200 bg-white shadow-elevated">
        <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
          <div>
            <h2 className="text-lg font-bold text-navy-900">
              {isEdit ? "Edit Customer" : "Add Customer"}
            </h2>
            <p className="text-xs text-slate-500">
              Customer details are isolated to your active business workspace.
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
              id="cust-name"
              label="Customer / Contact name *"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Acme Technologies Pvt Ltd"
              required
            />
            <Input
              id="cust-company"
              label="Company / Legal name"
              value={companyName}
              onChange={(e) => setCompanyName(e.target.value)}
              placeholder="Optional trading name"
            />
            <Input
              id="cust-email"
              label="Email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="accounts@client.in"
            />
            <Input
              id="cust-phone"
              label="Phone"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="+91 98765 43210"
            />
            <Input
              id="cust-gstin"
              label="GSTIN (optional)"
              value={gstin}
              onChange={(e) => {
                const val = e.target.value.toUpperCase();
                setGstin(val);
                if (val.length >= 2 && /^\d{2}/.test(val) && !stateCode) {
                  setStateCode(val.slice(0, 2));
                }
              }}
              placeholder="27AAPFU0939F1ZV"
              maxLength={15}
            />
            <div className="flex flex-col gap-1.5">
              <label htmlFor="cust-state" className="text-xs font-medium text-navy-900">
                State (GST Code)
              </label>
              <select
                id="cust-state"
                value={stateCode}
                onChange={(e) => setStateCode(e.target.value)}
                className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm text-navy-900 focus:border-navy-600 focus:outline-none focus:ring-2 focus:ring-navy-100"
              >
                <option value="">Select state…</option>
                {INDIAN_GST_STATES.map((st) => (
                  <option key={st.code} value={st.code}>
                    {st.code} — {st.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="flex flex-col gap-1.5">
            <label htmlFor="cust-address" className="text-xs font-medium text-navy-900">
              Billing Address
            </label>
            <textarea
              id="cust-address"
              rows={2}
              value={billingAddress}
              onChange={(e) => setBillingAddress(e.target.value)}
              placeholder="Street, Area, City, PIN code"
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-navy-900 placeholder:text-slate-400 focus:border-navy-600 focus:outline-none focus:ring-2 focus:ring-navy-100"
            />
          </div>

          <div className="flex flex-col gap-1.5">
            <label htmlFor="cust-notes" className="text-xs font-medium text-navy-900">
              Notes
            </label>
            <textarea
              id="cust-notes"
              rows={2}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Internal billing notes…"
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-navy-900 placeholder:text-slate-400 focus:border-navy-600 focus:outline-none focus:ring-2 focus:ring-navy-100"
            />
          </div>

          <div className="flex justify-end gap-2.5 border-t border-slate-200 pt-4">
            <Button type="button" variant="outline" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={saving}>
              {saving ? "Saving…" : isEdit ? "Save changes" : "Add customer"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
