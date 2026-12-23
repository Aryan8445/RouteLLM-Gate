import { useCallback, useEffect, useRef, useState } from "react";
import { Activity, Database, RefreshCw, Trash2, Zap } from "lucide-react";
import { api } from "./api";
import { MetricsStrip } from "./components/MetricsStrip";
import { ProvidersPanel } from "./components/ProvidersPanel";
import { SandboxPanel } from "./components/SandboxPanel";
import { TeamsPanel } from "./components/TeamsPanel";
import { TraceLedger } from "./components/TraceLedger";
import type { CacheStats, OverviewMetrics, ProviderStatus, RequestTrace, TeamConfig } from "./types";

export default function App() {
  const [overview, setOverview] = useState<OverviewMetrics | null>(null);
  const [teams, setTeams] = useState<TeamConfig[]>([]);
  const [providers, setProviders] = useState<ProviderStatus[]>([]);
  const [traces, setTraces] = useState<RequestTrace[]>([]);
  const [cacheStats, setCacheStats] = useState<CacheStats | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const reqSeqRef = useRef(0);

  const refresh = useCallback(async () => {
    const seq = ++reqSeqRef.current;
    const [ov, tm, pv, tr, cs] = await Promise.all([
      api.getOverview(),
      api.getTeams(),
      api.getProviders(),
      api.getTraces(),
      api.getCacheStats(),
    ]);
    if (seq !== reqSeqRef.current) return;
    setOverview(ov);
    setTeams(tm);
    setProviders(pv);
    setTraces(tr);
    setCacheStats(cs);
    setNotice((prev) => (prev === "Backend unreachable." ? null : prev));
  }, []);

  useEffect(() => {
    refresh().catch(() => setNotice("Backend unreachable."));
    const timer = window.setInterval(() => {
      refresh().catch(() => {});
    }, 5000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  async function handleSimulateTraffic() {
    setBusy(true);
    setNotice(null);
    try {
      const res = await api.simulateBurst();
      await refresh();
      setNotice(`Dispatched ${res.executed} mixed routing, cache, and failover requests.`);
    } catch {
      setNotice("Failed to dispatch simulated traffic.");
    } finally {
      setBusy(false);
    }
  }

  async function handleClearLedger() {
    try {
      await Promise.all([api.clearTraces(), api.clearCache()]);
      await refresh();
      setNotice("Cleared trace ledger and semantic cache.");
    } catch {
      setNotice("Failed to clear trace ledger.");
    }
  }

  async function handleToggleOutage(name: string, nextOutage: boolean) {
    try {
      await api.patchProvider(name, { simulated_outage: nextOutage });
      await refresh();
    } catch {
      setNotice(`Failed to update provider ${name}.`);
    }
  }

  async function handleResetCircuit(name: string) {
    try {
      await api.patchProvider(name, { reset_circuit: true });
      await refresh();
    } catch {
      setNotice(`Failed to reset circuit for ${name}.`);
    }
  }

  async function handleUpdateTeam(
    teamId: string,
    body: {
      monthly_budget_usd?: number;
      rpm_limit?: number;
      burst_capacity?: number;
      reset_spend?: boolean;
    },
  ) {
    try {
      await api.patchTeam(teamId, body);
      await refresh();
    } catch {
      setNotice(`Failed to update team ${teamId}.`);
    }
  }

  async function handleSendCompletion(apiKey: string, model: string, prompt: string) {
    const result = await api.sendCompletion(apiKey, model, prompt);
    await refresh();
    return result;
  }

  return (
    <div className="min-h-screen lg:h-screen lg:overflow-hidden flex flex-col bg-paper text-ink">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:px-3 focus:py-1.5 focus:bg-cobalt focus:text-white focus:text-xs"
      >
        Skip to main content
      </a>

      <header className="h-12 border-b border-rule bg-surface px-4 flex items-center justify-between gap-4 shrink-0">
        <div className="flex items-center gap-3 min-w-0">
          <svg
            width="20"
            height="20"
            viewBox="0 0 20 20"
            fill="none"
            aria-hidden="true"
            className="shrink-0"
          >
            <rect x="1" y="1" width="18" height="18" rx="2" stroke="#19191B" strokeWidth="1.5" />
            <path d="M4.5 10H9.5M9.5 10L13.5 6H15.5M9.5 10L13.5 14H15.5" stroke="#1D4ED8" strokeWidth="1.6" />
          </svg>
          <h1 className="text-[14px] font-bold tracking-tight text-ink whitespace-nowrap">
            RouteLLM Gate
          </h1>
          <span className="hidden sm:inline-flex items-center px-2 py-0.5 text-[11px] font-medium border border-rule bg-paper text-muted rounded-[2px] num">
            {overview ? overview.mode : "simulate"} mode
          </span>
          <span className="hidden md:inline-flex items-center gap-1 text-[11px] text-muted num whitespace-nowrap">
            <Database className="w-3 h-3" aria-hidden="true" />
            {cacheStats?.entries ?? 0} cached
          </span>
          <span className="hidden lg:inline-flex items-center text-[11px] text-muted num whitespace-nowrap">
            {overview?.rate_limiter_backend ?? "in-memory-token-bucket"}
          </span>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <a
            href="/metrics"
            target="_blank"
            rel="noreferrer"
            className="hidden sm:inline-flex items-center gap-1 h-8 px-2.5 text-[11px] font-medium border border-rule bg-paper text-ink hover:border-cobalt hover:text-cobalt rounded-[2px] num"
          >
            <Activity className="w-3.5 h-3.5" aria-hidden="true" />
            /metrics
          </a>
          <button
            type="button"
            onClick={() => refresh()}
            aria-label="Refresh telemetry"
            className="inline-flex items-center justify-center w-8 h-8 border border-rule bg-paper text-ink hover:border-cobalt hover:text-cobalt rounded-[2px]"
          >
            <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />
          </button>
          <button
            type="button"
            onClick={handleClearLedger}
            className="hidden sm:inline-flex items-center gap-1 h-8 px-2.5 text-[11px] font-medium border border-rule bg-paper text-ink hover:border-bad hover:text-bad rounded-[2px]"
          >
            <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
            Clear
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={handleSimulateTraffic}
            className="inline-flex items-center gap-1.5 h-8 px-3 text-[12px] font-medium bg-cobalt hover:bg-cobaltHover disabled:opacity-60 text-white rounded-[2px] transition-colors whitespace-nowrap"
          >
            <Zap className="w-3.5 h-3.5" aria-hidden="true" />
            {busy ? "Running..." : "Simulate traffic"}
          </button>
        </div>
      </header>

      {notice && (
        <div
          role="status"
          aria-live="polite"
          className="px-4 py-1.5 text-[11px] bg-blue-50 border-b border-blue-200 text-cobalt flex items-center justify-between"
        >
          <span>{notice}</span>
          <button
            type="button"
            onClick={() => setNotice(null)}
            className="text-[11px] underline ml-4"
          >
            Dismiss
          </button>
        </div>
      )}

      <MetricsStrip overview={overview} />

      <main
        id="main"
        className="flex-1 grid grid-cols-1 lg:grid-cols-12 min-h-0 lg:overflow-hidden"
      >
        <div className="lg:col-span-5 lg:border-r border-rule flex flex-col lg:h-full lg:min-h-0 lg:overflow-y-auto ledger-scroll">
          <SandboxPanel teams={teams} onSend={handleSendCompletion} />
          <ProvidersPanel
            providers={providers}
            onToggleOutage={handleToggleOutage}
            onResetCircuit={handleResetCircuit}
          />
          <TeamsPanel teams={teams} onUpdateTeam={handleUpdateTeam} />
        </div>

        <div className="lg:col-span-7 flex flex-col lg:h-full lg:min-h-0 lg:overflow-hidden border-t border-rule lg:border-t-0">
          <TraceLedger traces={traces} teams={teams} />
        </div>
      </main>
    </div>
  );
}
