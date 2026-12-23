import type {
  CacheStats,
  CompletionResponse,
  OverviewMetrics,
  ProviderStatus,
  RequestTrace,
  TeamConfig,
} from "./types";

async function jsonOrThrow<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`${res.status}: ${text}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getOverview: () => fetch("/api/overview").then(jsonOrThrow<OverviewMetrics>),
  getTeams: () => fetch("/api/teams").then(jsonOrThrow<TeamConfig[]>),
  getProviders: () => fetch("/api/providers").then(jsonOrThrow<ProviderStatus[]>),
  getTraces: (teamId?: string) => {
    const q = teamId ? `?limit=120&team_id=${encodeURIComponent(teamId)}` : "?limit=120";
    return fetch(`/api/traces${q}`).then(jsonOrThrow<RequestTrace[]>);
  },
  getCacheStats: () => fetch("/api/cache/stats").then(jsonOrThrow<CacheStats>),
  clearCache: () => fetch("/api/cache/clear", { method: "POST" }).then(jsonOrThrow<{ entries: number }>),
  clearTraces: () => fetch("/api/traces", { method: "DELETE" }).then(jsonOrThrow<{ cleared: boolean }>),
  simulateBurst: () =>
    fetch("/api/simulate/burst", { method: "POST" }).then(jsonOrThrow<{ executed: number }>),
  patchProvider: (name: string, body: { simulated_outage?: boolean; reset_circuit?: boolean }) =>
    fetch(`/api/providers/${encodeURIComponent(name)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then(jsonOrThrow<ProviderStatus>),
  patchTeam: (
    teamId: string,
    body: {
      monthly_budget_usd?: number;
      rpm_limit?: number;
      burst_capacity?: number;
      reset_spend?: boolean;
    },
  ) =>
    fetch(`/api/teams/${encodeURIComponent(teamId)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then(jsonOrThrow<TeamConfig>),
  sendCompletion: async (
    apiKey: string,
    model: string,
    prompt: string,
  ): Promise<{ status: number; body: CompletionResponse; cacheHeader: string | null }> => {
    const res = await fetch("/v1/chat/completions", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${apiKey}`,
      },
      body: JSON.stringify({
        model,
        messages: [{ role: "user", content: prompt }],
      }),
    });
    const ct = res.headers.get("content-type") || "";
    const body = ct.includes("application/json")
      ? ((await res.json()) as CompletionResponse)
      : ({ error: { message: `Gateway returned non-JSON HTTP ${res.status}`, code: "bad_response", type: "gateway_error" } } as CompletionResponse);
    return { status: res.status, body, cacheHeader: res.headers.get("X-Cache") };
  },
};
