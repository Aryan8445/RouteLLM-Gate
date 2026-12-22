from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

REQUESTS_TOTAL = Counter(
    "routellm_requests_total",
    "Total gateway requests by team, provider, and status code",
    ["team_id", "provider", "status_code"],
)
CACHE_HITS_TOTAL = Counter(
    "routellm_cache_hits_total",
    "Total semantic cache hits",
    ["team_id"],
)
FAILOVERS_TOTAL = Counter(
    "routellm_failovers_total",
    "Total upstream failover transitions",
    ["from_provider", "to_provider"],
)
TOKENS_TOTAL = Counter(
    "routellm_tokens_total",
    "Total processed tokens",
    ["provider", "direction"],
)
COST_USD_TOTAL = Counter(
    "routellm_cost_usd_total",
    "Total USD spend recorded by the gateway",
    ["team_id", "provider"],
)
LATENCY_MS = Histogram(
    "routellm_latency_ms",
    "End-to-end gateway latency in milliseconds",
    ["provider", "cache_hit"],
    buckets=(2, 5, 10, 25, 50, 100, 200, 350, 500, 1000, 2500),
)
CIRCUIT_STATE = Gauge(
    "routellm_circuit_state",
    "Provider circuit state (0=closed, 1=half_open, 2=open)",
    ["provider"],
)
