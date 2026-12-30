"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { fetchBackendHealth, type HealthResponse } from "@/lib/api";

export type HealthState =
  | { kind: "loading" }
  | { kind: "ready"; data: HealthResponse; checkedAt: Date }
  | { kind: "offline"; message: string; checkedAt: Date };

interface HealthContextValue {
  state: HealthState;
  refresh: () => Promise<void>;
  isRefreshing: boolean;
}

const HealthContext = createContext<HealthContextValue | null>(null);

export function HealthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<HealthState>({ kind: "loading" });
  const [isRefreshing, setIsRefreshing] = useState(false);

  const runCheck = useCallback(async (signal?: AbortSignal) => {
    setIsRefreshing(true);
    try {
      const data = await fetchBackendHealth(signal);
      setState({ kind: "ready", data, checkedAt: new Date() });
    } catch (error) {
      if (signal?.aborted) {
        return;
      }
      const message =
        error instanceof Error
          ? error.message
          : "Unable to reach the FastAPI backend.";
      setState({ kind: "offline", message, checkedAt: new Date() });
    } finally {
      if (!signal?.aborted) {
        setIsRefreshing(false);
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void runCheck(controller.signal);
    return () => controller.abort();
  }, [runCheck]);

  const refresh = useCallback(async () => {
    await runCheck();
  }, [runCheck]);

  const value = useMemo(
    () => ({ state, refresh, isRefreshing }),
    [state, refresh, isRefreshing]
  );

  return <HealthContext.Provider value={value}>{children}</HealthContext.Provider>;
}

export function useBackendHealth(): HealthContextValue {
  const context = useContext(HealthContext);
  if (!context) {
    throw new Error("useBackendHealth must be used inside HealthProvider");
  }
  return context;
}
