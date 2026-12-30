"use client";

import { useEffect, useState } from "react";
import { AlertCircle, Check, Copy, ExternalLink, MessageCircle, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  ApiError,
  apiGetWhatsAppReminder,
  type WhatsAppReminder,
} from "@/lib/api";

export interface WhatsAppReminderModalProps {
  businessId: string;
  invoiceId: string | null;
  open: boolean;
  onClose: () => void;
}

export function WhatsAppReminderModal({
  businessId,
  invoiceId,
  open,
  onClose,
}: WhatsAppReminderModalProps) {
  const [reminder, setReminder] = useState<WhatsAppReminder | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!open || !invoiceId) return;
    let active = true;
    setLoading(true);
    setError(null);
    setCopied(false);

    apiGetWhatsAppReminder(businessId, invoiceId)
      .then((data) => {
        if (active) setReminder(data);
      })
      .catch((err: unknown) => {
        if (active) {
          setError(err instanceof ApiError ? err.message : "Could not generate reminder.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [open, businessId, invoiceId]);

  if (!open) return null;

  const handleCopy = async () => {
    if (!reminder) return;
    try {
      await navigator.clipboard.writeText(reminder.message);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-navy-950/60 p-4 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-label="WhatsApp Payment Reminder"
    >
      <div className="w-full max-w-lg rounded-2xl border border-slate-200 bg-white shadow-elevated">
        <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
          <div className="flex items-center gap-2">
            <MessageCircle className="h-5 w-5 text-positive" aria-hidden="true" />
            <div>
              <h2 className="text-base font-bold text-navy-900">WhatsApp Reminder</h2>
              <p className="text-[11px] text-slate-500">
                Click-to-WhatsApp link — message is not sent automatically.
              </p>
            </div>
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

        <div className="space-y-4 p-6">
          {loading ? (
            <p className="text-sm text-slate-500">Generating reminder message…</p>
          ) : error ? (
            <div className="flex items-start gap-2 rounded-xl border border-negative-border bg-negative-soft p-3 text-xs text-negative">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{error}</span>
            </div>
          ) : reminder ? (
            <>
              <div className="rounded-xl border border-slate-200 bg-surface-canvas p-4">
                <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  Generated Message
                </p>
                <p className="whitespace-pre-line text-sm leading-relaxed text-navy-900">
                  {reminder.message}
                </p>
              </div>

              {!reminder.whatsapp_url ? (
                <p className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
                  This customer does not have a valid phone number saved yet. You can copy the
                  message below or update the customer&apos;s phone number to enable the direct
                  WhatsApp link.
                </p>
              ) : null}

              <p className="text-[11px] text-slate-500">{reminder.disclaimer}</p>

              <div className="flex flex-wrap justify-end gap-2 border-t border-slate-200 pt-4">
                <Button variant="outline" size="sm" onClick={() => void handleCopy()}>
                  {copied ? (
                    <>
                      <Check className="h-3.5 w-3.5 text-positive" aria-hidden="true" />
                      Copied
                    </>
                  ) : (
                    <>
                      <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                      Copy Message
                    </>
                  )}
                </Button>
                {reminder.whatsapp_url ? (
                  <a
                    href={reminder.whatsapp_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex h-8 items-center justify-center gap-1.5 rounded-lg bg-positive px-3 text-xs font-semibold text-white hover:bg-emerald-700"
                  >
                    <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                    Open in WhatsApp
                  </a>
                ) : null}
              </div>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
