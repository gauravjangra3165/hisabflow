"use client";

import { CheckCircle2, Database, RefreshCw, Server, XCircle, AlertTriangle } from "lucide-react";
import { useBackendHealth } from "@/components/health/health-context";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { API_BASE_URL } from "@/lib/api";

export function SystemStatusCard() {
  const { state, refresh, isRefreshing } = useBackendHealth();

  const apiBadge =
    state.kind === "ready" ? (
      <Badge variant="positive">
        <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
        Reachable
      </Badge>
    ) : state.kind === "offline" ? (
      <Badge variant="negative">
        <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
        Offline
      </Badge>
    ) : (
      <Badge variant="neutral">Checking…</Badge>
    );

  const dbBadge =
    state.kind === "ready" ? (
      state.data.database.status === "connected" ? (
        <Badge variant="positive">
          <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
          Connected
        </Badge>
      ) : state.data.database.status === "not_configured" ? (
        <Badge variant="warning">
          <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
          Not configured
        </Badge>
      ) : (
        <Badge variant="negative">
          <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
          Unavailable
        </Badge>
      )
    ) : state.kind === "offline" ? (
      <Badge variant="neutral">Unknown</Badge>
    ) : (
      <Badge variant="neutral">Checking…</Badge>
    );

  return (
    <Card>
      <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <CardTitle>System &amp; Connectivity Status</CardTitle>
          <CardDescription>
            Live status fetched from <code className="rounded bg-slate-100 px-1 py-0.5 text-[11px] text-navy-900">{API_BASE_URL}/health</code>
          </CardDescription>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={() => void refresh()}
          disabled={isRefreshing}
        >
          <RefreshCw
            className={`h-3.5 w-3.5 ${isRefreshing ? "animate-spin" : ""}`}
            aria-hidden="true"
          />
          {isRefreshing ? "Checking…" : "Re-check connection"}
        </Button>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="rounded-xl border border-slate-200 bg-surface-canvas p-4">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-sm font-medium text-navy-900">
                <Server className="h-4 w-4 text-navy-600" aria-hidden="true" />
                FastAPI Backend
              </div>
              {apiBadge}
            </div>
            <p className="mt-2 text-xs leading-relaxed text-slate-600">
              {state.kind === "ready"
                ? `${state.data.service} v${state.data.version} (${state.data.environment})`
                : state.kind === "offline"
                ? `Could not connect to backend. ${state.message}. Start FastAPI on ${API_BASE_URL}.`
                : "Contacting FastAPI health endpoint…"}
            </p>
          </div>

          <div className="rounded-xl border border-slate-200 bg-surface-canvas p-4">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-sm font-medium text-navy-900">
                <Database className="h-4 w-4 text-navy-600" aria-hidden="true" />
                PostgreSQL Database
              </div>
              {dbBadge}
            </div>
            <p className="mt-2 text-xs leading-relaxed text-slate-600">
              {state.kind === "ready"
                ? state.data.database.message
                : state.kind === "offline"
                ? "Database status will appear once the FastAPI backend is reachable."
                : "Checking PostgreSQL connectivity…"}
            </p>
          </div>
        </div>

        {state.kind === "ready" || state.kind === "offline" ? (
          <p className="text-[11px] text-slate-400">
            Last checked: {state.checkedAt.toLocaleTimeString()}
          </p>
        ) : null}
      </CardContent>
    </Card>
  );
}
