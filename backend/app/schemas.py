from __future__ import annotations

from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatCompletionRequest(BaseModel):
    model: str = Field(default="auto")
    messages: list[ChatMessage]
    temperature: float = Field(default=0.3, ge=0.0, le=2.0)
    max_tokens: int = Field(default=256, ge=1, le=4096)


class TeamConfig(BaseModel):
    team_id: str
    display_name: str
    api_key: str
    monthly_budget_usd: float
    spent_usd: float
    rpm_limit: int
    burst_capacity: int
    allowed_tier: str


class TeamUpdate(BaseModel):
    monthly_budget_usd: Optional[float] = Field(default=None, gt=0)
    rpm_limit: Optional[int] = Field(default=None, ge=1, le=600)
    burst_capacity: Optional[int] = Field(default=None, ge=1, le=600)
    reset_spend: bool = False


class ProviderStatus(BaseModel):
    name: str
    tier: str
    model: str
    input_cost_per_1k: float
    output_cost_per_1k: float
    circuit_state: CircuitState
    consecutive_failures: int
    simulated_outage: bool
    total_requests: int
    total_failures: int
    avg_latency_ms: float


class ProviderToggle(BaseModel):
    simulated_outage: Optional[bool] = None
    reset_circuit: bool = False


class RequestTrace(BaseModel):
    trace_id: str
    timestamp: str
    team_id: str
    requested_model: str
    selected_provider: str
    selected_model: str
    complexity: str
    route_reason: str
    status_code: int
    cache_hit: bool
    cache_similarity: float
    failover_attempts: list[str]
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    baseline_cost_usd: float
    latency_ms: float
    prompt_preview: str
    error: Optional[str] = None


class OverviewMetrics(BaseModel):
    total_requests: int
    success_rate_pct: float
    cache_hit_rate_pct: float
    failover_count: int
    rate_limited_count: int
    budget_blocked_count: int
    total_spent_usd: float
    total_baseline_usd: float
    total_saved_usd: float
    p50_latency_ms: float
    p95_latency_ms: float
    mode: str
    rate_limiter_backend: str
