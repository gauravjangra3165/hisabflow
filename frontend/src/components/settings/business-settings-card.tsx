"use client";

import { useState, type FormEvent } from "react";
import { AlertCircle, Building2, CheckCircle2, Plus } from "lucide-react";
import { useAuth } from "@/components/auth/auth-context";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ApiError } from "@/lib/api";

export function BusinessSettingsCard() {
  const { activeBusiness, businesses, switchBusiness, createBusiness } = useAuth();
  const [name, setName] = useState("");
  const [gstin, setGstin] = useState("");
  const [city, setCity] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);

  const handleCreate = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    setSuccess(null);

    if (name.trim().length < 2) {
      setError("Business name must be at least 2 characters.");
      return;
    }

    setCreating(true);
    try {
      await createBusiness({
        name: name.trim(),
        gstin: gstin.trim() || undefined,
        city: city.trim() || undefined,
      });
      setName("");
      setGstin("");
      setCity("");
      setSuccess("New isolated business workspace created and set active.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create business.");
    } finally {
      setCreating(false);
    }
  };

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between gap-2">
          <CardTitle className="flex items-center gap-2">
            <Building2 className="h-4 w-4 text-navy-600" aria-hidden="true" />
            Business Workspaces
          </CardTitle>
          <Badge variant="navy">{businesses.length} accessible</Badge>
        </div>
        <CardDescription>
          Each business has strictly isolated financial records and role-based permissions.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        <div className="grid gap-3 sm:grid-cols-2">
          {businesses.map((biz) => {
            const isActive = biz.id === activeBusiness?.id;
            return (
              <div
                key={biz.id}
                className={`flex items-center justify-between gap-3 rounded-xl border p-3.5 ${
                  isActive
                    ? "border-navy-600 bg-navy-50"
                    : "border-slate-200 bg-surface-canvas"
                }`}
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-navy-900">{biz.name}</p>
                  <p className="mt-0.5 text-xs text-slate-500">
                    {biz.currency_code} · Role:{" "}
                    <span className="font-medium capitalize text-navy-800">{biz.role}</span>
                  </p>
                </div>
                {isActive ? (
                  <Badge variant="positive">Active</Badge>
                ) : (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => void switchBusiness(biz.id)}
                  >
                    Switch
                  </Button>
                )}
              </div>
            );
          })}
        </div>

        <form onSubmit={(e) => void handleCreate(e)} className="space-y-3 border-t border-slate-200 pt-4">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Create Another Isolated Business
          </p>

          {error ? (
            <div className="flex items-start gap-2 rounded-xl border border-negative-border bg-negative-soft p-3 text-xs text-negative">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{error}</span>
            </div>
          ) : null}
          {success ? (
            <div className="flex items-start gap-2 rounded-xl border border-positive-border bg-positive-soft p-3 text-xs text-positive">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{success}</span>
            </div>
          ) : null}

          <div className="grid gap-3 sm:grid-cols-3">
            <Input
              id="biz-name"
              label="Business name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Acme Consulting LLP"
              required
            />
            <Input
              id="biz-gstin"
              label="GSTIN (optional)"
              value={gstin}
              onChange={(e) => setGstin(e.target.value)}
              placeholder="27AAPFU0939F1ZV"
              maxLength={15}
            />
            <Input
              id="biz-city"
              label="City (optional)"
              value={city}
              onChange={(e) => setCity(e.target.value)}
              placeholder="Mumbai"
            />
          </div>

          <Button type="submit" size="sm" disabled={creating}>
            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
            {creating ? "Creating…" : "Create business"}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
