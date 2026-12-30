"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  Archive,
  ArchiveRestore,
  Eye,
  Pencil,
  Plus,
  Search,
  Users,
} from "lucide-react";
import { useAuth } from "@/components/auth/auth-context";
import { CustomerFormModal } from "@/components/customers/customer-form-modal";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  ApiError,
  apiArchiveCustomer,
  apiListCustomers,
  apiRestoreCustomer,
  type CustomerSummary,
} from "@/lib/api";
import { formatINR, toNumeric } from "@/lib/currency";

export default function CustomersPage() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id ?? null;
  const role = activeBusiness?.role ?? "viewer";
  const canWrite = role !== "viewer";
  const canArchive = role === "owner" || role === "admin" || role === "accountant";

  const [customers, setCustomers] = useState<CustomerSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<"active" | "archived" | "all">("active");
  const [gstFilter, setGstFilter] = useState<"all" | "with" | "without">("all");
  const [modalOpen, setModalOpen] = useState(false);
  const [editingCustomer, setEditingCustomer] = useState<CustomerSummary | null>(null);

  const loadCustomers = useCallback(async () => {
    if (!businessId) return;
    setLoading(true);
    setError(null);
    try {
      const data = await apiListCustomers(businessId, {
        search: search.trim() || undefined,
        status: statusFilter,
        has_gstin: gstFilter === "with" ? true : gstFilter === "without" ? false : undefined,
      });
      setCustomers(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load customers.");
    } finally {
      setLoading(false);
    }
  }, [businessId, search, statusFilter, gstFilter]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadCustomers();
    }, 180);
    return () => window.clearTimeout(timer);
  }, [loadCustomers]);

  const metrics = useMemo(() => {
    const totalOutstanding = customers.reduce(
      (sum, c) => sum + toNumeric(c.outstanding_balance),
      0
    );
    const gstCount = customers.filter((c) => Boolean(c.gstin)).length;
    return { total: customers.length, gstCount, totalOutstanding };
  }, [customers]);

  const handleArchiveToggle = async (customer: CustomerSummary) => {
    if (!businessId) return;
    setError(null);
    try {
      if (customer.is_active) {
        await apiArchiveCustomer(businessId, customer.id);
      } else {
        await apiRestoreCustomer(businessId, customer.id);
      }
      await loadCustomers();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update customer status.");
    }
  };

  if (!businessId) {
    return (
      <Card className="p-8 text-center text-sm text-slate-500">
        Select or create a business workspace to manage customers.
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header row */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-navy-900">Customers</h2>
          <p className="text-xs text-slate-500">
            Manage client GSTIN profiles, billing addresses, and real-time INR receivables.
          </p>
        </div>
        {canWrite ? (
          <Button
            onClick={() => {
              setEditingCustomer(null);
              setModalOpen(true);
            }}
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            Add Customer
          </Button>
        ) : null}
      </div>

      {/* KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-3">
        <Card>
          <CardContent className="p-5">
            <p className="text-xs font-medium text-slate-500">Customers Shown</p>
            <p className="mt-1 text-2xl font-bold text-navy-900">{metrics.total}</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <p className="text-xs font-medium text-slate-500">GST Registered</p>
            <p className="mt-1 text-2xl font-bold text-navy-900">{metrics.gstCount}</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <p className="text-xs font-medium text-slate-500">Outstanding Receivables</p>
            <p
              className={`mt-1 text-2xl font-bold ${
                metrics.totalOutstanding > 0 ? "text-negative" : "text-positive"
              }`}
            >
              {formatINR(metrics.totalOutstanding)}
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Search & Filters */}
      <Card>
        <CardContent className="flex flex-col gap-3 p-4 md:flex-row md:items-center md:justify-between">
          <div className="relative flex-1">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search by name, company, email, phone, or GSTIN…"
              aria-label="Search customers"
              className="h-10 w-full rounded-lg border border-slate-300 bg-white pl-9 pr-3 text-sm text-navy-900 placeholder:text-slate-400 focus:border-navy-600 focus:outline-none focus:ring-2 focus:ring-navy-100"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              value={statusFilter}
              onChange={(e) =>
                setStatusFilter(e.target.value as "active" | "archived" | "all")
              }
              aria-label="Filter by customer status"
              className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-xs font-medium text-navy-900 focus:border-navy-600 focus:outline-none"
            >
              <option value="active">Active</option>
              <option value="archived">Archived</option>
              <option value="all">All Statuses</option>
            </select>

            <select
              value={gstFilter}
              onChange={(e) => setGstFilter(e.target.value as "all" | "with" | "without")}
              aria-label="Filter by GST registration"
              className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-xs font-medium text-navy-900 focus:border-navy-600 focus:outline-none"
            >
              <option value="all">All GST Types</option>
              <option value="with">With GSTIN</option>
              <option value="without">Without GSTIN</option>
            </select>
          </div>
        </CardContent>
      </Card>

      {error ? (
        <div className="flex items-start gap-2 rounded-xl border border-negative-border bg-negative-soft p-3 text-xs text-negative">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      ) : null}

      {/* Customer Table */}
      <Card className="overflow-hidden">
        {loading ? (
          <div className="p-10 text-center text-sm text-slate-500">Loading customers…</div>
        ) : customers.length === 0 ? (
          <div className="flex flex-col items-center justify-center p-12 text-center">
            <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-navy-50 text-navy-800">
              <Users className="h-6 w-6" aria-hidden="true" />
            </div>
            <h3 className="text-base font-semibold text-navy-900">No customers found</h3>
            <p className="mt-1 max-w-md text-xs text-slate-500">
              {search || statusFilter !== "active" || gstFilter !== "all"
                ? "Try adjusting your search or filter criteria."
                : "Add your first customer to start creating GST-compliant INR invoices."}
            </p>
            {canWrite ? (
              <Button
                className="mt-4"
                onClick={() => {
                  setEditingCustomer(null);
                  setModalOpen(true);
                }}
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
                Add Customer
              </Button>
            ) : null}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead className="border-b border-slate-200 bg-surface-canvas text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-5 py-3">Customer</th>
                  <th className="px-4 py-3">Contact</th>
                  <th className="px-4 py-3">GSTIN</th>
                  <th className="px-4 py-3 text-right">Invoices</th>
                  <th className="px-4 py-3 text-right">Outstanding</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {customers.map((customer) => {
                  const outstanding = toNumeric(customer.outstanding_balance);
                  return (
                    <tr key={customer.id} className="transition-colors hover:bg-slate-50/70">
                      <td className="px-5 py-3.5">
                        <Link
                          href={`/customers/${customer.id}`}
                          className="font-semibold text-navy-900 hover:underline"
                        >
                          {customer.name}
                        </Link>
                        {customer.company_name ? (
                          <p className="text-xs text-slate-500">{customer.company_name}</p>
                        ) : null}
                      </td>
                      <td className="px-4 py-3.5 text-xs text-slate-600">
                        <p>{customer.email || "—"}</p>
                        <p className="text-slate-400">{customer.phone || ""}</p>
                      </td>
                      <td className="px-4 py-3.5 font-mono text-xs text-slate-700">
                        {customer.gstin || "—"}
                      </td>
                      <td className="px-4 py-3.5 text-right text-xs font-medium text-navy-900">
                        {customer.invoice_count}
                      </td>
                      <td
                        className={`px-4 py-3.5 text-right text-xs font-semibold ${
                          outstanding > 0 ? "text-negative" : "text-slate-700"
                        }`}
                      >
                        {formatINR(outstanding)}
                      </td>
                      <td className="px-4 py-3.5">
                        <Badge variant={customer.is_active ? "positive" : "neutral"}>
                          {customer.is_active ? "Active" : "Archived"}
                        </Badge>
                      </td>
                      <td className="px-5 py-3.5">
                        <div className="flex items-center justify-end gap-1.5">
                          <Link
                            href={`/customers/${customer.id}`}
                            aria-label={`View ${customer.name}`}
                            className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-500 hover:bg-slate-100 hover:text-navy-900"
                          >
                            <Eye className="h-4 w-4" aria-hidden="true" />
                          </Link>
                          {canWrite ? (
                            <button
                              type="button"
                              onClick={() => {
                                setEditingCustomer(customer);
                                setModalOpen(true);
                              }}
                              aria-label={`Edit ${customer.name}`}
                              className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-500 hover:bg-slate-100 hover:text-navy-900"
                            >
                              <Pencil className="h-4 w-4" aria-hidden="true" />
                            </button>
                          ) : null}
                          {canArchive ? (
                            <button
                              type="button"
                              onClick={() => void handleArchiveToggle(customer)}
                              aria-label={
                                customer.is_active
                                  ? `Archive ${customer.name}`
                                  : `Restore ${customer.name}`
                              }
                              title={customer.is_active ? "Archive" : "Restore"}
                              className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-500 hover:bg-slate-100 hover:text-navy-900"
                            >
                              {customer.is_active ? (
                                <Archive className="h-4 w-4" aria-hidden="true" />
                              ) : (
                                <ArchiveRestore className="h-4 w-4" aria-hidden="true" />
                              )}
                            </button>
                          ) : null}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <CustomerFormModal
        businessId={businessId}
        customer={editingCustomer}
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        onSaved={() => void loadCustomers()}
      />
    </div>
  );
}
