import { useEffect, useMemo, useRef, useState } from "react";
import { Copy, Check, X } from "lucide-react";
import type { RequestTrace, TeamConfig } from "../types";

interface Props {
  traces: RequestTrace[];
  teams: TeamConfig[];
}

type StatusFilter = "all" | "200" | "cache" | "failover" | "429" | "402" | "502";

function formatTime(iso: string): string {
  try {
    return new Date(iso).toLocaleTimeString([], {
      hour12: false,
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  } catch {
    return iso.slice(11, 19);
  }
}

function statusClass(code: number): string {
  if (code === 200) return "text-ok bg-green-50 border-green-200";
  if (code === 429) return "text-warn bg-amber-50 border-amber-200";
  return "text-bad bg-red-50 border-red-200";
}

export function TraceLedger({ traces, teams }: Props) {
  const [teamFilter, setTeamFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [selected, setSelected] = useState<RequestTrace | null>(null);
  const [copied, setCopied] = useState(false);
  const copyTimerRef = useRef<number | null>(null);

  useEffect(() => {
    if (selected && !traces.some((t) => t.trace_id === selected.trace_id)) {
      setSelected(null);
    }
  }, [traces, selected]);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current !== null) window.clearTimeout(copyTimerRef.current);
    };
  }, []);

  const filtered = useMemo(() => {
    return traces.filter((t) => {
      if (teamFilter !== "all" && t.team_id !== teamFilter) return false;
      if (statusFilter === "200") return t.status_code === 200;
      if (statusFilter === "cache") return t.cache_hit;
      if (statusFilter === "failover") return t.failover_attempts.length > 0;
      if (statusFilter === "429") return t.status_code === 429;
      if (statusFilter === "402") return t.status_code === 402;
      if (statusFilter === "502") return t.status_code === 502;
      return true;
    });
  }, [traces, teamFilter, statusFilter]);

  async function copyJson(trace: RequestTrace) {
    try {
      await navigator.clipboard.writeText(JSON.stringify(trace, null, 2));
      setCopied(true);
      if (copyTimerRef.current !== null) window.clearTimeout(copyTimerRef.current);
      copyTimerRef.current = window.setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopied(false);
    }
  }

  return (
    <section aria-labelledby="ledger-heading" className="flex flex-col h-full bg-surface min-h-[420px]">
      <div className="px-4 py-3 border-b border-rule flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 id="ledger-heading" className="text-[13px] font-semibold text-ink">
            Clearinghouse trace ledger
          </h2>
          <p className="text-[11px] text-muted">
            Showing <span className="num">{filtered.length}</span> of{" "}
            <span className="num">{traces.length}</span> recorded gateway requests
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label htmlFor="filter-team" className="sr-only">
            Filter by team
          </label>
          <select
            id="filter-team"
            value={teamFilter}
            onChange={(e) => setTeamFilter(e.target.value)}
            className="h-7 px-2 text-[11px] bg-paper border border-rule rounded-[2px] text-ink"
          >
            <option value="all">All teams</option>
            {teams.map((t) => (
              <option key={t.team_id} value={t.team_id}>
                {t.team_id}
              </option>
            ))}
          </select>

          <label htmlFor="filter-status" className="sr-only">
            Filter by status
          </label>
          <select
            id="filter-status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as StatusFilter)}
            className="h-7 px-2 text-[11px] bg-paper border border-rule rounded-[2px] text-ink"
          >
            <option value="all">All outcomes</option>
            <option value="200">HTTP 200</option>
            <option value="cache">Cache hits</option>
            <option value="failover">Failovers</option>
            <option value="429">HTTP 429 (rate limit)</option>
            <option value="402">HTTP 402 (budget)</option>
            <option value="502">HTTP 502 (outage)</option>
          </select>
        </div>
      </div>

      <div className="flex-1 overflow-auto ledger-scroll">
        <table className="w-full text-left border-collapse">
          <thead className="sticky top-0 bg-paper border-b border-rule z-10">
            <tr className="text-[11px] font-medium text-muted">
              <th className="py-2 px-3 whitespace-nowrap">Time</th>
              <th className="py-2 px-2 whitespace-nowrap">Team</th>
              <th className="py-2 px-2 whitespace-nowrap">Provider</th>
              <th className="py-2 px-2 whitespace-nowrap">Prompt</th>
              <th className="py-2 px-2 whitespace-nowrap">Status</th>
              <th className="py-2 px-2 whitespace-nowrap text-right">Tokens</th>
              <th className="py-2 px-2 whitespace-nowrap text-right">Cost</th>
              <th className="py-2 px-3 whitespace-nowrap text-right">Latency</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-rule text-[12px]">
            {filtered.length === 0 ? (
              <tr>
                <td colSpan={8} className="py-12 px-4 text-center text-[12px] text-muted">
                  No requests match this filter yet. Click <strong className="text-ink">Simulate traffic</strong> or send a prompt from the left panel.
                </td>
              </tr>
            ) : (
              filtered.map((t) => {
                const active = selected?.trace_id === t.trace_id;
                return (
                  <tr
                    key={t.trace_id}
                    onClick={() => setSelected(active ? null : t)}
                    tabIndex={0}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        setSelected(active ? null : t);
                      }
                    }}
                    className={`cursor-pointer transition-colors ${
                      active ? "bg-blue-50/70" : "hover:bg-paper/80"
                    }`}
                  >
                    <td className="num py-2 px-3 text-[11px] text-muted whitespace-nowrap">
                      {formatTime(t.timestamp)}
                    </td>
                    <td className="num py-2 px-2 text-[11px] text-ink whitespace-nowrap">
                      {t.team_id}
                    </td>
                    <td className="py-2 px-2 whitespace-nowrap">
                      <div className="flex items-center gap-1.5">
                        <span
                          className={`num text-[11px] font-medium ${
                            t.cache_hit ? "text-cobalt" : t.failover_attempts.length > 0 ? "text-warn" : "text-ink"
                          }`}
                        >
                          {t.selected_provider}
                        </span>
                        {t.cache_hit && (
                          <span className="num px-1 py-0 text-[10px] border border-blue-200 bg-blue-50 text-cobalt rounded-[2px]">
                            HIT
                          </span>
                        )}
                        {t.failover_attempts.length > 0 && t.status_code === 200 && (
                          <span className="num px-1 py-0 text-[10px] border border-amber-200 bg-amber-50 text-warn rounded-[2px]">
                            FO
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="py-2 px-2 max-w-[220px] truncate text-[12px] text-ink">
                      {t.prompt_preview}
                    </td>
                    <td className="py-2 px-2 whitespace-nowrap">
                      <span
                        className={`num px-1.5 py-0.5 text-[10px] font-semibold border rounded-[2px] ${statusClass(
                          t.status_code,
                        )}`}
                      >
                        {t.status_code}
                      </span>
                    </td>
                    <td className="num py-2 px-2 text-[11px] text-muted text-right whitespace-nowrap">
                      {t.prompt_tokens + t.completion_tokens}
                    </td>
                    <td className="num py-2 px-2 text-[11px] text-ink text-right whitespace-nowrap">
                      ${t.cost_usd.toFixed(5)}
                    </td>
                    <td className="num py-2 px-3 text-[11px] text-ink text-right whitespace-nowrap">
                      {t.latency_ms.toFixed(1)} ms
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      {selected && (
        <div className="border-t border-ruleStrong bg-paper px-4 pt-3 pb-4 space-y-2 shrink-0">
          <div className="flex items-start justify-between gap-2">
            <div>
              <div className="flex items-center gap-2">
                <span className="num text-[12px] font-semibold text-ink">{selected.trace_id}</span>
                <span className="num text-[11px] text-muted">
                  complexity={selected.complexity}
                </span>
                {selected.cache_similarity > 0 && (
                  <span className="num text-[11px] text-cobalt">
                    sim={selected.cache_similarity.toFixed(3)}
                  </span>
                )}
              </div>
              <p className="text-[12px] text-muted mt-0.5">{selected.route_reason}</p>
            </div>
            <div className="flex items-center gap-1.5 shrink-0">
              <button
                type="button"
                onClick={() => copyJson(selected)}
                className="inline-flex items-center gap-1 h-7 px-2 text-[11px] font-medium border border-rule bg-surface text-ink hover:border-cobalt rounded-[2px]"
              >
                {copied ? <Check className="w-3 h-3 text-ok" aria-hidden="true" /> : <Copy className="w-3 h-3" aria-hidden="true" />}
                {copied ? "Copied" : "Copy JSON"}
              </button>
              <button
                type="button"
                onClick={() => setSelected(null)}
                aria-label="Close trace detail"
                className="inline-flex items-center justify-center w-7 h-7 border border-rule bg-surface text-muted hover:text-ink rounded-[2px]"
              >
                <X className="w-3.5 h-3.5" aria-hidden="true" />
              </button>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-[11px] border-t border-rule pt-2">
            <div>
              <span className="text-muted block">Selected model</span>
              <span className="num text-ink font-medium">{selected.selected_model}</span>
            </div>
            <div>
              <span className="text-muted block">Failover hops</span>
              <span className="num text-ink font-medium">
                {selected.failover_attempts.length > 0 ? selected.failover_attempts.join(" -> ") : "none"}
              </span>
            </div>
            <div>
              <span className="text-muted block">Frontier baseline</span>
              <span className="num text-ink font-medium">${selected.baseline_cost_usd.toFixed(5)}</span>
            </div>
            <div>
              <span className="text-muted block">Saved</span>
              <span className="num text-ok font-medium">
                ${Math.max(0, selected.baseline_cost_usd - selected.cost_usd).toFixed(5)}
              </span>
            </div>
          </div>

          <p className="text-[12px] text-ink bg-surface border border-rule px-2.5 py-1.5 rounded-[2px]">
            {selected.prompt_preview}
          </p>
        </div>
      )}
    </section>
  );
}
