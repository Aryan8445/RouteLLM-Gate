import type { OverviewMetrics } from "../types";

interface Props {
  overview: OverviewMetrics | null;
}

function fmtUsd(value: number): string {
  if (value === 0) return "$0.0000";
  if (value < 0.01) return `$${value.toFixed(5)}`;
  return `$${value.toFixed(4)}`;
}

export function MetricsStrip({ overview }: Props) {
  const savedPct =
    overview && overview.total_baseline_usd > 0
      ? Math.round((overview.total_saved_usd / overview.total_baseline_usd) * 100)
      : 0;

  const cells = [
    {
      label: "Total requests",
      value: overview ? String(overview.total_requests) : "0",
      detail: overview
        ? `${overview.rate_limited_count} throttled, ${overview.budget_blocked_count} over budget`
        : "Awaiting traffic",
      tone: "text-ink",
    },
    {
      label: "Success rate",
      value: overview ? `${overview.success_rate_pct.toFixed(1)}%` : "100.0%",
      detail: "HTTP 200 responses",
      tone: overview && overview.success_rate_pct < 90 ? "text-warn" : "text-ok",
    },
    {
      label: "Semantic cache hit",
      value: overview ? `${overview.cache_hit_rate_pct.toFixed(1)}%` : "0.0%",
      detail: "Served at $0.0000 upstream cost",
      tone: "text-cobalt",
    },
    {
      label: "Circuit failovers",
      value: overview ? String(overview.failover_count) : "0",
      detail: "Recovered on fallback tier",
      tone: overview && overview.failover_count > 0 ? "text-warn" : "text-ink",
    },
    {
      label: "Saved vs. frontier",
      value: overview ? fmtUsd(overview.total_saved_usd) : "$0.0000",
      detail: overview
        ? `${savedPct}% below ${fmtUsd(overview.total_baseline_usd)} baseline`
        : "Compared to claude-sonnet-4",
      tone: "text-ok",
    },
    {
      label: "Latency p50 / p95",
      value: overview ? `${overview.p50_latency_ms.toFixed(0)} / ${overview.p95_latency_ms.toFixed(0)} ms` : "0 / 0 ms",
      detail: overview ? `Spent ${fmtUsd(overview.total_spent_usd)}` : "End-to-end gateway time",
      tone: "text-ink",
    },
  ];

  return (
    <section
      aria-label="Gateway summary metrics"
      className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 border-b border-rule bg-surface"
    >
      {cells.map((cell, idx) => (
        <div
          key={cell.label}
          className={`px-4 py-3 ${idx % 2 === 1 ? "border-l border-rule" : ""} ${
            idx >= 2 ? "border-t border-rule md:border-t-0" : ""
          } ${idx >= 3 ? "md:border-t md:border-rule lg:border-t-0" : ""} ${
            idx > 0 ? "lg:border-l lg:border-rule" : ""
          }`}
        >
          <p className="text-[11px] font-medium text-muted">{cell.label}</p>
          <p className={`num mt-1 text-[20px] font-semibold leading-tight tracking-tight ${cell.tone}`}>
            {cell.value}
          </p>
          <p className="mt-0.5 text-[11px] text-muted truncate">{cell.detail}</p>
        </div>
      ))}
    </section>
  );
}
