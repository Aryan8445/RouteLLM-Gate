import { useState } from "react";
import { ArrowRight, Play } from "lucide-react";
import type { CompletionResponse, TeamConfig } from "../types";

interface Props {
  teams: TeamConfig[];
  onSend: (apiKey: string, model: string, prompt: string) => Promise<{
    status: number;
    body: CompletionResponse;
    cacheHeader: string | null;
  }>;
}

const PRESETS = [
  {
    label: "Simple",
    model: "auto",
    teamId: "product-search",
    prompt: "Summarize our refund window for annual subscriptions.",
  },
  {
    label: "Near-duplicate",
    model: "auto",
    teamId: "platform-core",
    prompt: "Summarize our refund window for annual subscriptions?",
  },
  {
    label: "Complex",
    model: "auto",
    teamId: "platform-core",
    prompt:
      "Compare distributed consensus trade-offs between Raft and Paxos, and debug a SQL deadlock migration schema.",
  },
  {
    label: "Budget probe",
    model: "anthropic-sonnet",
    teamId: "eval-ci",
    prompt: "Generate a detailed architecture evaluation checklist for our deployment migration.",
  },
];

export function SandboxPanel({ teams, onSend }: Props) {
  const [teamId, setTeamId] = useState("platform-core");
  const [model, setModel] = useState("auto");
  const [prompt, setPrompt] = useState(PRESETS[0].prompt);
  const [sending, setSending] = useState(false);
  const [receipt, setReceipt] = useState<{
    status: number;
    body: CompletionResponse;
    cacheHeader: string | null;
  } | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const selectedTeam = teams.find((t) => t.team_id === teamId) ?? teams[0];

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedTeam || !prompt.trim()) return;
    setSending(true);
    setErrorMsg(null);
    try {
      const res = await onSend(selectedTeam.api_key, model, prompt.trim());
      setReceipt(res);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Request failed");
    } finally {
      setSending(false);
    }
  }

  function statusTone(status: number): string {
    if (status === 200) return "text-ok bg-green-50 border-green-200";
    if (status === 429) return "text-warn bg-amber-50 border-amber-200";
    return "text-bad bg-red-50 border-red-200";
  }

  return (
    <section aria-labelledby="sandbox-heading" className="border-b border-rule bg-surface px-4 py-3">
      <div className="flex items-center justify-between gap-2 mb-2">
        <div>
          <h2 id="sandbox-heading" className="text-[13px] font-semibold text-ink">
            Request dispatch
          </h2>
          <p className="text-[11px] text-muted">
            POST <span className="num">/v1/chat/completions</span>
          </p>
        </div>
        <div className="flex flex-wrap gap-1">
          {PRESETS.map((preset) => (
            <button
              key={preset.label}
              type="button"
              onClick={() => {
                setTeamId(preset.teamId);
                setModel(preset.model);
                setPrompt(preset.prompt);
              }}
              className="px-2 py-1 text-[11px] font-medium border border-rule bg-paper text-ink hover:border-cobalt hover:text-cobalt transition-colors rounded-[2px]"
            >
              {preset.label}
            </button>
          ))}
        </div>
      </div>

      <form onSubmit={handleSubmit} className="space-y-2.5">
        <div className="grid grid-cols-2 gap-2">
          <div>
            <label htmlFor="sandbox-team" className="block text-[11px] font-medium text-muted mb-1">
              Team key
            </label>
            <select
              id="sandbox-team"
              value={selectedTeam?.team_id ?? ""}
              onChange={(e) => setTeamId(e.target.value)}
              className="w-full h-8 px-2 text-[12px] bg-paper border border-rule rounded-[2px] text-ink"
            >
              {teams.map((t) => (
                <option key={t.team_id} value={t.team_id}>
                  {t.team_id} ({t.allowed_tier})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="sandbox-model" className="block text-[11px] font-medium text-muted mb-1">
              Target model
            </label>
            <select
              id="sandbox-model"
              value={model}
              onChange={(e) => setModel(e.target.value)}
              className="w-full h-8 px-2 text-[12px] bg-paper border border-rule rounded-[2px] text-ink num"
            >
              <option value="auto">auto (complexity router)</option>
              <option value="openai-mini">openai-mini</option>
              <option value="anthropic-sonnet">anthropic-sonnet</option>
              <option value="ollama-local">ollama-local</option>
            </select>
          </div>
        </div>

        <div>
          <label htmlFor="sandbox-prompt" className="block text-[11px] font-medium text-muted mb-1">
            Prompt payload
          </label>
          <textarea
            id="sandbox-prompt"
            rows={2}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Enter a prompt to test routing, cache similarity, budgets, or failover."
            className="w-full px-2.5 py-2 text-[12px] leading-relaxed bg-paper border border-rule rounded-[2px] text-ink resize-none"
          />
        </div>

        <div className="flex items-center justify-between gap-2">
          <span className="num text-[11px] text-muted truncate">
            {selectedTeam ? `Bearer ${selectedTeam.api_key}` : ""}
          </span>
          <button
            type="submit"
            disabled={sending || !prompt.trim()}
            className="inline-flex items-center gap-1.5 h-8 px-3 text-[12px] font-medium bg-cobalt hover:bg-cobaltHover disabled:opacity-50 text-white rounded-[2px] transition-colors shrink-0"
          >
            <Play className="w-3.5 h-3.5" aria-hidden="true" />
            {sending ? "Dispatching..." : "Send request"}
          </button>
        </div>
      </form>

      {errorMsg && (
        <p role="alert" className="mt-3 px-2.5 py-2 text-[12px] border border-red-200 bg-red-50 text-bad rounded-[2px]">
          {errorMsg}
        </p>
      )}

      {receipt && (
        <div
          aria-live="polite"
          className="mt-3 border border-rule bg-paper p-2.5 rounded-[2px] space-y-2"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className={`num px-1.5 py-0.5 text-[11px] font-semibold border rounded-[2px] ${statusTone(receipt.status)}`}>
                HTTP {receipt.status}
              </span>
              {receipt.body.gateway && (
                <span className="num text-[11px] text-ink font-medium inline-flex items-center gap-1">
                  {receipt.body.gateway.failover_attempts.length > 0 && (
                    <>
                      <span className="text-warn">
                        {receipt.body.gateway.failover_attempts.join(", ")}
                      </span>
                      <ArrowRight className="w-3 h-3 text-muted" aria-hidden="true" />
                    </>
                  )}
                  {receipt.body.gateway.selected_provider}
                </span>
              )}
              {receipt.cacheHeader === "HIT" && (
                <span className="num px-1.5 py-0.5 text-[10px] font-semibold border border-blue-200 bg-blue-50 text-cobalt rounded-[2px]">
                  CACHE HIT {receipt.body.gateway?.cache_similarity.toFixed(3)}
                </span>
              )}
            </div>
            {receipt.body.gateway && (
              <span className="num text-[11px] text-muted">
                {receipt.body.gateway.latency_ms.toFixed(1)} ms / ${receipt.body.gateway.cost_usd.toFixed(5)}
              </span>
            )}
          </div>

          {receipt.body.gateway ? (
            <>
              <p className="text-[11px] text-muted">{receipt.body.gateway.route_reason}</p>
              <p className="text-[12px] text-ink leading-snug border-t border-rule pt-2">
                {receipt.body.choices?.[0]?.message.content}
              </p>
            </>
          ) : (
            <p className="text-[12px] text-bad">{receipt.body.error?.message}</p>
          )}
        </div>
      )}
    </section>
  );
}
