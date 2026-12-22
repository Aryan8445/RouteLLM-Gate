import { RotateCcw } from "lucide-react";
import type { CircuitState, ProviderStatus } from "../types";

interface Props {
  providers: ProviderStatus[];
  onToggleOutage: (name: string, nextOutage: boolean) => Promise<void>;
  onResetCircuit: (name: string) => Promise<void>;
}

function circuitBadge(state: CircuitState): { label: string; cls: string } {
  if (state === "open") {
    return { label: "Open", cls: "text-bad bg-red-50 border-red-200" };
  }
  if (state === "half_open") {
    return { label: "Half-open", cls: "text-warn bg-amber-50 border-amber-200" };
  }
  return { label: "Closed", cls: "text-ok bg-green-50 border-green-200" };
}

export function ProvidersPanel({ providers, onToggleOutage, onResetCircuit }: Props) {
  return (
    <section aria-labelledby="providers-heading" className="border-b border-rule bg-surface px-4 py-3">
      <div className="flex items-center justify-between mb-2">
        <div>
          <h2 id="providers-heading" className="text-[13px] font-semibold text-ink">
            Upstream circuit breakers
          </h2>
          <p className="text-[11px] text-muted">
            Trips open after 2 consecutive failures; skips until recovery window
          </p>
        </div>
      </div>

      <div className="border border-rule rounded-[2px] divide-y divide-rule">
        {providers.map((p) => {
          const badge = circuitBadge(p.circuit_state);
          return (
            <div key={p.name} className="px-3 py-2 flex items-center justify-between gap-3">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span className="num text-[12px] font-semibold text-ink">{p.name}</span>
                  <span className={`px-1.5 py-0.5 text-[10px] font-semibold border rounded-[2px] ${badge.cls}`}>
                    {badge.label}
                  </span>
                  {p.simulated_outage && (
                    <span className="px-1.5 py-0.5 text-[10px] font-semibold border border-red-200 bg-red-50 text-bad rounded-[2px]">
                      503 injected
                    </span>
                  )}
                </div>
                <p className="num mt-0.5 text-[11px] text-muted truncate">
                  {p.model} / ${p.input_cost_per_1k.toFixed(5)} in / {p.avg_latency_ms.toFixed(0)} ms avg /{" "}
                  {p.total_requests} req ({p.total_failures} fail)
                </p>
              </div>

              <div className="flex items-center gap-1.5 shrink-0">
                {p.circuit_state !== "closed" && (
                  <button
                    type="button"
                    onClick={() => onResetCircuit(p.name)}
                    aria-label={`Reset circuit for ${p.name}`}
                    className="inline-flex items-center gap-1 h-7 px-2 text-[11px] font-medium border border-rule bg-paper text-ink hover:border-cobalt hover:text-cobalt rounded-[2px]"
                  >
                    <RotateCcw className="w-3 h-3" aria-hidden="true" />
                    Reset
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => onToggleOutage(p.name, !p.simulated_outage)}
                  className={`h-7 px-2.5 text-[11px] font-medium border rounded-[2px] transition-colors ${
                    p.simulated_outage
                      ? "bg-ok border-ok text-white hover:opacity-90"
                      : "bg-paper border-rule text-ink hover:border-bad hover:text-bad"
                  }`}
                >
                  {p.simulated_outage ? "Restore" : "Inject 503"}
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
