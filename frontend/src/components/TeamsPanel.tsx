import { useState } from "react";
import { Pencil, RotateCcw, Check, X } from "lucide-react";
import type { TeamConfig } from "../types";

interface Props {
  teams: TeamConfig[];
  onUpdateTeam: (
    teamId: string,
    body: {
      monthly_budget_usd?: number;
      rpm_limit?: number;
      burst_capacity?: number;
      reset_spend?: boolean;
    },
  ) => Promise<void>;
}

export function TeamsPanel({ teams, onUpdateTeam }: Props) {
  const [editing, setEditing] = useState<string | null>(null);
  const [budgetDraft, setBudgetDraft] = useState("");
  const [rpmDraft, setRpmDraft] = useState("");

  function startEdit(team: TeamConfig) {
    setEditing(team.team_id);
    setBudgetDraft(String(team.monthly_budget_usd));
    setRpmDraft(String(team.rpm_limit));
  }

  async function saveEdit(teamId: string) {
    const budget = Number(budgetDraft);
    const rpm = Number(rpmDraft);
    if (!Number.isFinite(budget) || budget <= 0 || !Number.isFinite(rpm) || rpm < 1) return;
    await onUpdateTeam(teamId, { monthly_budget_usd: budget, rpm_limit: Math.round(rpm) });
    setEditing(null);
  }

  return (
    <section aria-labelledby="teams-heading" className="bg-surface p-4">
      <div className="mb-2.5">
        <h2 id="teams-heading" className="text-[13px] font-semibold text-ink">
          Team budgets &amp; token buckets
        </h2>
        <p className="text-[11px] text-muted">
          Hard stop returns HTTP 402 at budget cap and HTTP 429 on burst exhaustion
        </p>
      </div>

      <div className="border border-rule rounded-[2px] divide-y divide-rule">
        {teams.map((team) => {
          const ratio = team.monthly_budget_usd > 0 ? Math.min(100, (team.spent_usd / team.monthly_budget_usd) * 100) : 0;
          const barColor = ratio >= 100 ? "bg-bad" : ratio >= 70 ? "bg-warn" : "bg-cobalt";
          const isEditing = editing === team.team_id;

          return (
            <div key={team.team_id} className="px-3 py-2.5 space-y-1.5">
              <div className="flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="num text-[12px] font-semibold text-ink">{team.team_id}</span>
                    <span className="text-[11px] text-muted">{team.allowed_tier} tier</span>
                  </div>
                </div>

                <div className="flex items-center gap-1 shrink-0">
                  {!isEditing && (
                    <>
                      <button
                        type="button"
                        onClick={() => startEdit(team)}
                        aria-label={`Edit limits for ${team.team_id}`}
                        className="inline-flex items-center justify-center w-7 h-7 border border-rule bg-paper text-muted hover:text-cobalt hover:border-cobalt rounded-[2px]"
                      >
                        <Pencil className="w-3 h-3" aria-hidden="true" />
                      </button>
                      <button
                        type="button"
                        onClick={() => onUpdateTeam(team.team_id, { reset_spend: true })}
                        aria-label={`Reset spend for ${team.team_id}`}
                        title="Reset spend to $0"
                        className="inline-flex items-center justify-center w-7 h-7 border border-rule bg-paper text-muted hover:text-ink hover:border-ruleStrong rounded-[2px]"
                      >
                        <RotateCcw className="w-3 h-3" aria-hidden="true" />
                      </button>
                    </>
                  )}
                </div>
              </div>

              <div className="flex items-center justify-between text-[11px]">
                <span className="num text-ink">
                  ${team.spent_usd.toFixed(5)} / ${team.monthly_budget_usd.toFixed(4)}
                </span>
                <span className="num text-muted">
                  {team.rpm_limit} rpm / burst {team.burst_capacity}
                </span>
              </div>

              <div className="w-full h-1.5 bg-paper border border-rule overflow-hidden">
                <div className={`h-full ${barColor} transition-all`} style={{ width: `${ratio}%` }} />
              </div>

              {isEditing && (
                <div className="pt-1.5 flex flex-wrap items-end gap-2">
                  <div>
                    <label
                      htmlFor={`budget-${team.team_id}`}
                      className="block text-[10px] font-medium text-muted mb-0.5"
                    >
                      Budget ($)
                    </label>
                    <input
                      id={`budget-${team.team_id}`}
                      type="number"
                      step="0.001"
                      min="0.0001"
                      value={budgetDraft}
                      onChange={(e) => setBudgetDraft(e.target.value)}
                      className="num w-24 h-7 px-2 text-[11px] bg-paper border border-rule rounded-[2px]"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor={`rpm-${team.team_id}`}
                      className="block text-[10px] font-medium text-muted mb-0.5"
                    >
                      RPM
                    </label>
                    <input
                      id={`rpm-${team.team_id}`}
                      type="number"
                      min="1"
                      max="600"
                      value={rpmDraft}
                      onChange={(e) => setRpmDraft(e.target.value)}
                      className="num w-16 h-7 px-2 text-[11px] bg-paper border border-rule rounded-[2px]"
                    />
                  </div>
                  <button
                    type="button"
                    onClick={() => saveEdit(team.team_id)}
                    className="inline-flex items-center gap-1 h-7 px-2 text-[11px] font-medium bg-cobalt text-white rounded-[2px] hover:bg-cobaltHover"
                  >
                    <Check className="w-3 h-3" aria-hidden="true" />
                    Save
                  </button>
                  <button
                    type="button"
                    onClick={() => setEditing(null)}
                    className="inline-flex items-center gap-1 h-7 px-2 text-[11px] font-medium border border-rule bg-paper text-ink rounded-[2px]"
                  >
                    <X className="w-3 h-3" aria-hidden="true" />
                    Cancel
                  </button>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </section>
  );
}
