"use client";

import { useCallback, useEffect, useState } from "react";
import { apiClient, getApiBaseUrl } from "@/lib/api-client";
import type {
  LivenessResponse,
  ReadinessResponse,
  SystemInfoResponse,
} from "@/lib/types";
import { StatusBadge } from "./StatusBadge";

interface HealthState {
  loading: boolean;
  error: string | null;
  liveness: LivenessResponse | null;
  readiness: ReadinessResponse | null;
  systemInfo: SystemInfoResponse | null;
  checkedAt: string | null;
}

export function HealthPanel() {
  const [state, setState] = useState<HealthState>({
    loading: true,
    error: null,
    liveness: null,
    readiness: null,
    systemInfo: null,
    checkedAt: null,
  });

  const refresh = useCallback(async () => {
    setState((prev) => ({ ...prev, loading: true, error: null }));
    try {
      const [liveness, readiness, systemInfo] = await Promise.all([
        apiClient.getLiveness(),
        apiClient.getReadiness(),
        apiClient.getSystemInfo(),
      ]);
      setState({
        loading: false,
        error: null,
        liveness,
        readiness,
        systemInfo,
        checkedAt: new Date().toLocaleTimeString(),
      });
    } catch (err) {
      const message = err instanceof Error ? err.message : "Unable to reach backend API.";
      setState({
        loading: false,
        error: message,
        liveness: null,
        readiness: null,
        systemInfo: null,
        checkedAt: new Date().toLocaleTimeString(),
      });
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const pgCheck = state.readiness?.checks.postgres;
  const redisCheck = state.readiness?.checks.redis;

  return (
    <section
      aria-labelledby="system-health-heading"
      className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
        <div>
          <h2 id="system-health-heading" className="text-lg font-semibold text-brand-900">
            Backend Infrastructure Health
          </h2>
          <p className="text-sm text-slate-500">
            Target API: <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs">{getApiBaseUrl()}</code>
            {state.checkedAt ? ` · Last checked ${state.checkedAt}` : ""}
          </p>
        </div>
        <button
          type="button"
          onClick={() => void refresh()}
          disabled={state.loading}
          className="rounded-lg border border-brand-700 bg-brand-700 px-3.5 py-1.5 text-sm font-medium text-white transition hover:bg-brand-800 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {state.loading ? "Checking..." : "Refresh Status"}
        </button>
      </div>

      {state.error ? (
        <div
          role="alert"
          className="mt-4 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
        >
          <strong>Connection Error:</strong> {state.error}
        </div>
      ) : null}

      <div className="mt-4 grid gap-4 sm:grid-cols-3">
        <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-slate-700">API Liveness</span>
            <StatusBadge
              variant={state.loading ? "loading" : state.liveness ? "ok" : "error"}
              label={state.loading ? "Checking" : state.liveness ? "Alive" : "Offline"}
            />
          </div>
          <p className="mt-2 text-xs text-slate-500">
            {state.liveness ? `${state.liveness.service} · v${state.liveness.version}` : "GET /health/live"}
          </p>
        </div>

        <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-slate-700">PostgreSQL + pgvector</span>
            <StatusBadge
              variant={state.loading ? "loading" : pgCheck?.status === "ok" ? "ok" : "error"}
              label={state.loading ? "Checking" : pgCheck?.status === "ok" ? "Ready" : "Unavailable"}
            />
          </div>
          <p className="mt-2 text-xs text-slate-500">
            {pgCheck?.detail ? `Diagnostic: ${pgCheck.detail}` : "Relational, FTS & vector store"}
          </p>
        </div>

        <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-slate-700">Redis 7</span>
            <StatusBadge
              variant={state.loading ? "loading" : redisCheck?.status === "ok" ? "ok" : "error"}
              label={state.loading ? "Checking" : redisCheck?.status === "ok" ? "Ready" : "Unavailable"}
            />
          </div>
          <p className="mt-2 text-xs text-slate-500">
            {redisCheck?.detail ? `Diagnostic: ${redisCheck.detail}` : "Celery broker & cache"}
          </p>
        </div>
      </div>

      {state.systemInfo ? (
        <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
          <span className="font-semibold">Educational Notice:</span>{" "}
          {state.systemInfo.educational_disclaimer}
        </div>
      ) : null}
    </section>
  );
}
