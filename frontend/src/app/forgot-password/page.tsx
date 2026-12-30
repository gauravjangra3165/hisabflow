"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { AlertCircle, CheckCircle2 } from "lucide-react";
import { AuthShell } from "@/components/auth/auth-shell";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ApiError, apiForgotPassword } from "@/lib/api";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [devToken, setDevToken] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    setSuccessMessage(null);
    setDevToken(null);

    if (!email.trim().includes("@")) {
      setError("Please enter a valid email address.");
      return;
    }

    setSubmitting(true);
    try {
      const response = await apiForgotPassword(email.trim());
      setSuccessMessage(response.message);
      if (response.dev_reset_token) {
        setDevToken(response.dev_reset_token);
      }
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Unable to process password reset request right now."
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthShell
      title="Forgot your password?"
      subtitle="Enter your account email to request a single-use password reset token."
      footer={
        <Link href="/login" className="font-semibold text-navy-900 hover:underline">
          Back to sign in
        </Link>
      }
    >
      <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4" noValidate>
        {error ? (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-xl border border-negative-border bg-negative-soft p-3 text-xs text-negative"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </div>
        ) : null}

        {successMessage ? (
          <div className="space-y-2 rounded-xl border border-positive-border bg-positive-soft p-3 text-xs text-positive">
            <div className="flex items-start gap-2">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{successMessage}</span>
            </div>
            {devToken ? (
              <div className="mt-2 rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-amber-800">
                <p className="font-semibold">Development reset token (SMTP unset):</p>
                <p className="mt-1 break-all font-mono text-[11px]">{devToken}</p>
                <Link
                  href={`/reset-password?token=${encodeURIComponent(devToken)}`}
                  className="mt-2 inline-block font-semibold underline"
                >
                  Continue to Reset Password →
                </Link>
              </div>
            ) : null}
          </div>
        ) : null}

        <Input
          id="forgot-email"
          label="Email address"
          type="email"
          autoComplete="email"
          placeholder="you@company.in"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          required
        />

        <Button type="submit" size="lg" className="w-full" disabled={submitting}>
          {submitting ? "Submitting…" : "Request reset instructions"}
        </Button>
      </form>
    </AuthShell>
  );
}
