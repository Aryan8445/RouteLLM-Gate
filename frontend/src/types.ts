export type CircuitState = "closed" | "open" | "half_open";

export interface OverviewMetrics {
  total_requests: number;
  success_rate_pct: number;
  cache_hit_rate_pct: number;
  failover_count: number;
  rate_limited_count: number;
  budget_blocked_count: number;
  total_spent_usd: number;
  total_baseline_usd: number;
  total_saved_usd: number;
  p50_latency_ms: number;
  p95_latency_ms: number;
  mode: string;
  rate_limiter_backend: string;
}

export interface TeamConfig {
  team_id: string;
  display_name: string;
  api_key: string;
  monthly_budget_usd: number;
  spent_usd: number;
  rpm_limit: number;
  burst_capacity: number;
  allowed_tier: string;
}

export interface ProviderStatus {
  name: string;
  tier: string;
  model: string;
  input_cost_per_1k: number;
  output_cost_per_1k: number;
  circuit_state: CircuitState;
  consecutive_failures: number;
  simulated_outage: boolean;
  total_requests: number;
  total_failures: number;
  avg_latency_ms: number;
}

export interface RequestTrace {
  trace_id: string;
  timestamp: string;
  team_id: string;
  requested_model: string;
  selected_provider: string;
  selected_model: string;
  complexity: string;
  route_reason: string;
  status_code: number;
  cache_hit: boolean;
  cache_similarity: number;
  failover_attempts: string[];
  prompt_tokens: number;
  completion_tokens: number;
  cost_usd: number;
  baseline_cost_usd: number;
  latency_ms: number;
  prompt_preview: string;
  error?: string | null;
}

export interface CacheStats {
  entries: number;
  threshold: number;
  ttl_seconds: number;
}

export interface CompletionResponse {
  id?: string;
  model?: string;
  choices?: Array<{ message: { content: string } }>;
  error?: { message: string; code: string; type: string };
  trace_id?: string;
  gateway?: {
    trace_id: string;
    team_id: string;
    selected_provider: string;
    origin_provider?: string;
    complexity: string;
    route_reason: string;
    cache_hit: boolean;
    cache_similarity: number;
    failover_attempts: string[];
    cost_usd: number;
    baseline_cost_usd: number;
    latency_ms: number;
  };
}
