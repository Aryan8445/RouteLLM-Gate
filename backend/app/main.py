from __future__ import annotations

import os
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import AsyncIterator, Optional

import numpy as np
from fastapi import FastAPI, Header, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from .cache import SemanticCache
from .config import MODE
from .metrics import (
    CACHE_HITS_TOTAL,
    CIRCUIT_STATE,
    COST_USD_TOTAL,
    FAILOVERS_TOTAL,
    LATENCY_MS,
    REQUESTS_TOTAL,
    TOKENS_TOTAL,
)
from .providers import ProviderRegistry
from .rate_limiter import TokenBucketLimiter
from .router import classify_prompt
from .schemas import (
    ChatCompletionRequest,
    ChatMessage,
    CircuitState,
    OverviewMetrics,
    ProviderStatus,
    ProviderToggle,
    RequestTrace,
    TeamConfig,
    TeamUpdate,
)
from .storage import (
    clear_traces,
    get_team,
    get_team_by_key,
    init_db,
    list_teams,
    list_traces,
    reconcile_team_spend,
    record_trace,
    reserve_team_budget,
    update_team,
)

@asynccontextmanager
async def _lifespan(_: FastAPI) -> AsyncIterator[None]:
    init_db()
    _sync_circuit_gauges()
    yield


app = FastAPI(
    title="RouteLLM Gate",
    version="0.1.0",
    description="OpenAI-compatible LLM gateway with routing, semantic cache, rate limits, budgets, failover, and Prometheus metrics.",
    lifespan=_lifespan,
)

_CORS_ORIGINS = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", "http://localhost:5175,http://127.0.0.1:5175").split(",")
    if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

cache = SemanticCache()
limiter = TokenBucketLimiter()
registry = ProviderRegistry()

_CIRCUIT_MAP = {
    CircuitState.CLOSED: 0,
    CircuitState.HALF_OPEN: 1,
    CircuitState.OPEN: 2,
}


def _sync_circuit_gauges() -> None:
    for status in registry.status_list():
        CIRCUIT_STATE.labels(provider=status.name).set(_CIRCUIT_MAP[status.circuit_state])


def _extract_bearer(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return None


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _extract_prompt(messages: list[ChatMessage]) -> str:
    user_msgs = [m.content for m in messages if m.role == "user" and m.content.strip()]
    if user_msgs:
        return user_msgs[-1].strip()
    return " ".join(m.content.strip() for m in messages if m.content.strip())


def _apply_tier_policy(team: TeamConfig, chain: list[str], reason: str) -> tuple[list[str], str]:
    if team.allowed_tier == "fast":
        fast_chain = [p for p in chain if p != "anthropic-sonnet"]
        if fast_chain and fast_chain != chain:
            if chain[0] == "anthropic-sonnet":
                reason = f"{reason} Clamped by {team.team_id} fast-only tier policy."
            return fast_chain, reason
    return chain, reason


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "mode": MODE,
        "rate_limiter_backend": limiter.backend_name,
        "cache_entries": cache.size(),
        "providers": len(registry.providers),
    }


@app.get("/metrics")
def metrics() -> Response:
    _sync_circuit_gauges()
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


async def _execute_completion(
    req: ChatCompletionRequest,
    team: TeamConfig,
    force_fail_provider: Optional[str] = None,
) -> tuple[dict, dict[str, str], int]:
    trace_id = f"tr_{uuid.uuid4().hex[:12]}"
    t0 = time.perf_counter()
    prompt = _extract_prompt(req.messages)
    if not prompt:
        raise HTTPException(status_code=400, detail="messages must contain non-empty content")

    complexity, route_reason, chain = classify_prompt(prompt, req.model)
    chain, route_reason = _apply_tier_policy(team, chain, route_reason)
    prompt_preview = prompt.replace("\n", " ")[:120]

    prompt_tokens_est = max(8, int(len(prompt.split()) * 1.35))
    completion_tokens_est = min(req.max_tokens, 48)
    baseline_est = registry.baseline_frontier_cost(prompt_tokens_est, completion_tokens_est)

    if team.spent_usd >= team.monthly_budget_usd:
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        trace = RequestTrace(
            trace_id=trace_id,
            timestamp=_utc_now_iso(),
            team_id=team.team_id,
            requested_model=req.model,
            selected_provider="none",
            selected_model="blocked",
            complexity=complexity,
            route_reason="Monthly team spend budget exhausted.",
            status_code=402,
            cache_hit=False,
            cache_similarity=0.0,
            failover_attempts=[],
            prompt_tokens=prompt_tokens_est,
            completion_tokens=0,
            cost_usd=0.0,
            baseline_cost_usd=0.0,
            latency_ms=latency_ms,
            prompt_preview=prompt_preview,
            error=f"Team budget exhausted (${team.spent_usd:.4f} / ${team.monthly_budget_usd:.4f}).",
        )
        record_trace(trace)
        REQUESTS_TOTAL.labels(team_id=team.team_id, provider="none", status_code="402").inc()
        LATENCY_MS.labels(provider="none", cache_hit="false").observe(latency_ms)
        return (
            {
                "error": {
                    "message": trace.error,
                    "type": "insufficient_budget",
                    "code": "budget_exceeded",
                },
                "trace_id": trace_id,
            },
            {"X-Trace-Id": trace_id, "X-Cache": "MISS"},
            402,
        )

    allowed, remaining = limiter.allow(team.team_id, team.rpm_limit, team.burst_capacity)
    if not allowed:
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        trace = RequestTrace(
            trace_id=trace_id,
            timestamp=_utc_now_iso(),
            team_id=team.team_id,
            requested_model=req.model,
            selected_provider="none",
            selected_model="throttled",
            complexity=complexity,
            route_reason=f"Token bucket depleted (rpm={team.rpm_limit}, burst={team.burst_capacity}).",
            status_code=429,
            cache_hit=False,
            cache_similarity=0.0,
            failover_attempts=[],
            prompt_tokens=prompt_tokens_est,
            completion_tokens=0,
            cost_usd=0.0,
            baseline_cost_usd=0.0,
            latency_ms=latency_ms,
            prompt_preview=prompt_preview,
            error="Rate limit exceeded; retry after refill window.",
        )
        record_trace(trace)
        REQUESTS_TOTAL.labels(team_id=team.team_id, provider="none", status_code="429").inc()
        LATENCY_MS.labels(provider="none", cache_hit="false").observe(latency_ms)
        return (
            {
                "error": {
                    "message": trace.error,
                    "type": "rate_limit_error",
                    "code": "rate_limit_exceeded",
                },
                "trace_id": trace_id,
            },
            {
                "X-Trace-Id": trace_id,
                "X-RateLimit-Remaining": str(remaining),
                "Retry-After": "2",
            },
            429,
        )

    cache_scope = f"{team.allowed_tier}:{req.model}:{round(req.temperature, 1)}"
    cached, sim = cache.lookup(prompt, scope=cache_scope)
    if cached is not None:
        latency_ms = round(max(1.2, (time.perf_counter() - t0) * 1000.0), 2)
        completion_tokens = max(8, len(cached.response_text.split()))
        baseline_cost = registry.baseline_frontier_cost(prompt_tokens_est, completion_tokens)
        trace = RequestTrace(
            trace_id=trace_id,
            timestamp=_utc_now_iso(),
            team_id=team.team_id,
            requested_model=req.model,
            selected_provider="semantic-cache",
            selected_model=cached.model,
            complexity=complexity,
            route_reason=f"Semantic cache hit (cosine {sim:.3f} >= {cache.threshold:.2f}).",
            status_code=200,
            cache_hit=True,
            cache_similarity=sim,
            failover_attempts=[],
            prompt_tokens=prompt_tokens_est,
            completion_tokens=completion_tokens,
            cost_usd=0.0,
            baseline_cost_usd=baseline_cost,
            latency_ms=latency_ms,
            prompt_preview=prompt_preview,
        )
        record_trace(trace)
        REQUESTS_TOTAL.labels(team_id=team.team_id, provider="semantic-cache", status_code="200").inc()
        CACHE_HITS_TOTAL.labels(team_id=team.team_id).inc()
        LATENCY_MS.labels(provider="semantic-cache", cache_hit="true").observe(latency_ms)
        payload = {
            "id": f"chatcmpl-{trace_id}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": cached.model,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": cached.response_text},
                    "finish_reason": "stop",
                }
            ],
            "usage": {
                "prompt_tokens": prompt_tokens_est,
                "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens_est + completion_tokens,
            },
            "gateway": {
                "trace_id": trace_id,
                "team_id": team.team_id,
                "selected_provider": "semantic-cache",
                "origin_provider": cached.provider,
                "complexity": complexity,
                "route_reason": trace.route_reason,
                "cache_hit": True,
                "cache_similarity": sim,
                "failover_attempts": [],
                "cost_usd": 0.0,
                "baseline_cost_usd": baseline_cost,
                "latency_ms": latency_ms,
            },
        }
        headers = {
            "X-Trace-Id": trace_id,
            "X-Cache": "HIT",
            "X-Cache-Similarity": str(sim),
            "X-Selected-Provider": "semantic-cache",
            "X-Failover-Count": "0",
            "X-RateLimit-Remaining": str(remaining),
        }
        return payload, headers, 200

    failover_attempts: list[str] = []
    last_error = "No healthy providers available."
    prev_failed: Optional[str] = None

    reserved_usd = max(0.000001, baseline_est)
    if not reserve_team_budget(team.team_id, reserved_usd):
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        msg = f"Team budget exhausted (${team.spent_usd:.4f} / ${team.monthly_budget_usd:.4f})."
        trace = RequestTrace(
            trace_id=trace_id,
            timestamp=_utc_now_iso(),
            team_id=team.team_id,
            requested_model=req.model,
            selected_provider="none",
            selected_model="blocked",
            complexity=complexity,
            route_reason="Monthly team spend budget exhausted.",
            status_code=402,
            cache_hit=False,
            cache_similarity=sim,
            failover_attempts=[],
            prompt_tokens=prompt_tokens_est,
            completion_tokens=0,
            cost_usd=0.0,
            baseline_cost_usd=0.0,
            latency_ms=latency_ms,
            prompt_preview=prompt_preview,
            error=msg,
        )
        record_trace(trace)
        REQUESTS_TOTAL.labels(team_id=team.team_id, provider="none", status_code="402").inc()
        LATENCY_MS.labels(provider="none", cache_hit="false").observe(latency_ms)
        return (
            {
                "error": {"message": msg, "type": "insufficient_budget", "code": "budget_exceeded"},
                "trace_id": trace_id,
            },
            {"X-Trace-Id": trace_id, "X-Cache": "MISS"},
            402,
        )

    for candidate in chain:
        if force_fail_provider and candidate == force_fail_provider:
            last_error = f"{candidate}: simulated probe failover"
            failover_attempts.append(f"{candidate}:probe_failover")
            prev_failed = candidate
            continue
        if not registry.can_attempt(candidate):
            failover_attempts.append(f"{candidate}:circuit_open")
            prev_failed = candidate
            continue
        try:
            reply, p_tok, c_tok, prov_latency = await registry.invoke(candidate, prompt, req.max_tokens)
            registry.record_success(candidate, prov_latency)
            if prev_failed is not None:
                FAILOVERS_TOTAL.labels(from_provider=prev_failed, to_provider=candidate).inc()
            spec = registry.providers[candidate]
            cost = registry.compute_cost(candidate, p_tok, c_tok)
            baseline_cost = registry.baseline_frontier_cost(p_tok, c_tok)
            reconcile_team_spend(team.team_id, reserved_usd, cost)
            cache.store(prompt, reply, spec.model, candidate, scope=cache_scope)

            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            total_latency = round(elapsed_ms if MODE == "live" else (prov_latency + elapsed_ms), 2)
            trace = RequestTrace(
                trace_id=trace_id,
                timestamp=_utc_now_iso(),
                team_id=team.team_id,
                requested_model=req.model,
                selected_provider=candidate,
                selected_model=spec.model,
                complexity=complexity,
                route_reason=(
                    f"{route_reason} Failed over after {len(failover_attempts)} attempt(s)."
                    if failover_attempts
                    else route_reason
                ),
                status_code=200,
                cache_hit=False,
                cache_similarity=sim,
                failover_attempts=failover_attempts,
                prompt_tokens=p_tok,
                completion_tokens=c_tok,
                cost_usd=cost,
                baseline_cost_usd=baseline_cost,
                latency_ms=total_latency,
                prompt_preview=prompt_preview,
            )
            record_trace(trace)
            REQUESTS_TOTAL.labels(team_id=team.team_id, provider=candidate, status_code="200").inc()
            TOKENS_TOTAL.labels(provider=candidate, direction="prompt").inc(p_tok)
            TOKENS_TOTAL.labels(provider=candidate, direction="completion").inc(c_tok)
            COST_USD_TOTAL.labels(team_id=team.team_id, provider=candidate).inc(cost)
            LATENCY_MS.labels(provider=candidate, cache_hit="false").observe(total_latency)
            _sync_circuit_gauges()

            payload = {
                "id": f"chatcmpl-{trace_id}",
                "object": "chat.completion",
                "created": int(time.time()),
                "model": spec.model,
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": reply},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {
                    "prompt_tokens": p_tok,
                    "completion_tokens": c_tok,
                    "total_tokens": p_tok + c_tok,
                },
                "gateway": {
                    "trace_id": trace_id,
                    "team_id": team.team_id,
                    "selected_provider": candidate,
                    "complexity": complexity,
                    "route_reason": trace.route_reason,
                    "cache_hit": False,
                    "cache_similarity": sim,
                    "failover_attempts": failover_attempts,
                    "cost_usd": cost,
                    "baseline_cost_usd": baseline_cost,
                    "latency_ms": total_latency,
                },
            }
            headers = {
                "X-Trace-Id": trace_id,
                "X-Cache": "MISS",
                "X-Cache-Similarity": str(sim),
                "X-Selected-Provider": candidate,
                "X-Failover-Count": str(len(failover_attempts)),
                "X-RateLimit-Remaining": str(remaining),
            }
            return payload, headers, 200
        except Exception as exc:
            registry.record_failure(candidate)
            last_error = str(exc)
            failover_attempts.append(f"{candidate}:error")
            prev_failed = candidate

    reconcile_team_spend(team.team_id, reserved_usd, 0.0)
    _sync_circuit_gauges()
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    trace = RequestTrace(
        trace_id=trace_id,
        timestamp=_utc_now_iso(),
        team_id=team.team_id,
        requested_model=req.model,
        selected_provider="none",
        selected_model="unavailable",
        complexity=complexity,
        route_reason="All candidate providers failed or circuits open.",
        status_code=502,
        cache_hit=False,
        cache_similarity=sim,
        failover_attempts=failover_attempts,
        prompt_tokens=prompt_tokens_est,
        completion_tokens=0,
        cost_usd=0.0,
        baseline_cost_usd=baseline_est,
        latency_ms=latency_ms,
        prompt_preview=prompt_preview,
        error=last_error,
    )
    record_trace(trace)
    REQUESTS_TOTAL.labels(team_id=team.team_id, provider="none", status_code="502").inc()
    LATENCY_MS.labels(provider="none", cache_hit="false").observe(latency_ms)
    return (
        {
            "error": {
                "message": f"All upstream providers failed: {last_error}",
                "type": "upstream_unavailable",
                "code": "bad_gateway",
            },
            "trace_id": trace_id,
            "failover_attempts": failover_attempts,
        },
        {
            "X-Trace-Id": trace_id,
            "X-Cache": "MISS",
            "X-Failover-Count": str(len(failover_attempts)),
        },
        502,
    )


@app.post("/v1/chat/completions")
async def chat_completions(
    req: ChatCompletionRequest,
    authorization: Optional[str] = Header(default=None),
) -> JSONResponse:
    token = _extract_bearer(authorization)
    if not token:
        raise HTTPException(status_code=401, detail="Missing Authorization: Bearer <team_api_key> header")
    team = get_team_by_key(token)
    if team is None:
        raise HTTPException(status_code=401, detail="Invalid team API key")

    payload, headers, status_code = await _execute_completion(req, team)
    return JSONResponse(content=payload, status_code=status_code, headers=headers)


@app.get("/api/overview", response_model=OverviewMetrics)
def overview() -> OverviewMetrics:
    traces = list_traces(limit=1000)
    total = len(traces)
    if total == 0:
        return OverviewMetrics(
            total_requests=0,
            success_rate_pct=100.0,
            cache_hit_rate_pct=0.0,
            failover_count=0,
            rate_limited_count=0,
            budget_blocked_count=0,
            total_spent_usd=0.0,
            total_baseline_usd=0.0,
            total_saved_usd=0.0,
            p50_latency_ms=0.0,
            p95_latency_ms=0.0,
            mode=MODE,
            rate_limiter_backend=limiter.backend_name,
        )

    ok_count = sum(1 for t in traces if t.status_code == 200)
    cache_hits = sum(1 for t in traces if t.cache_hit)
    failovers = sum(1 for t in traces if t.failover_attempts and t.status_code == 200)
    rate_limited = sum(1 for t in traces if t.status_code == 429)
    budget_blocked = sum(1 for t in traces if t.status_code == 402)
    spent = sum(t.cost_usd for t in traces)
    baseline = sum(t.baseline_cost_usd for t in traces)
    latencies = [t.latency_ms for t in traces if t.status_code == 200]
    p50 = float(np.percentile(latencies, 50)) if latencies else 0.0
    p95 = float(np.percentile(latencies, 95)) if latencies else 0.0

    return OverviewMetrics(
        total_requests=total,
        success_rate_pct=round((ok_count / total) * 100.0, 1),
        cache_hit_rate_pct=round((cache_hits / total) * 100.0, 1),
        failover_count=failovers,
        rate_limited_count=rate_limited,
        budget_blocked_count=budget_blocked,
        total_spent_usd=round(spent, 6),
        total_baseline_usd=round(baseline, 6),
        total_saved_usd=round(max(0.0, baseline - spent), 6),
        p50_latency_ms=round(p50, 2),
        p95_latency_ms=round(p95, 2),
        mode=MODE,
        rate_limiter_backend=limiter.backend_name,
    )


@app.get("/api/teams", response_model=list[TeamConfig])
def get_teams() -> list[TeamConfig]:
    return list_teams()


@app.patch("/api/teams/{team_id}", response_model=TeamConfig)
def patch_team(team_id: str, body: TeamUpdate) -> TeamConfig:
    updated = update_team(
        team_id=team_id,
        monthly_budget_usd=body.monthly_budget_usd,
        rpm_limit=body.rpm_limit,
        burst_capacity=body.burst_capacity,
        reset_spend=body.reset_spend,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="Team not found")
    if body.burst_capacity is not None or body.rpm_limit is not None:
        limiter.reset(team_id)
    return updated


@app.get("/api/providers", response_model=list[ProviderStatus])
def get_providers() -> list[ProviderStatus]:
    return registry.status_list()


@app.patch("/api/providers/{name}", response_model=ProviderStatus)
def patch_provider(name: str, body: ProviderToggle) -> ProviderStatus:
    if name not in registry.providers:
        raise HTTPException(status_code=404, detail="Provider not found")
    if body.simulated_outage is not None:
        registry.set_outage(name, body.simulated_outage)
    if body.reset_circuit:
        registry.reset_circuit(name)
    _sync_circuit_gauges()
    return next(p for p in registry.status_list() if p.name == name)


@app.get("/api/traces", response_model=list[RequestTrace])
def get_traces(
    limit: int = Query(default=60, ge=1, le=500),
    team_id: Optional[str] = Query(default=None),
) -> list[RequestTrace]:
    return list_traces(limit=limit, team_id=team_id)


@app.delete("/api/traces")
def delete_traces() -> dict:
    clear_traces()
    return {"cleared": True}


@app.get("/api/cache/stats")
def cache_stats() -> dict:
    return {
        "entries": cache.size(),
        "threshold": cache.threshold,
        "ttl_seconds": cache.ttl_seconds,
    }


@app.post("/api/cache/clear")
def clear_cache() -> dict:
    cache.clear()
    return {"entries": 0}


@app.post("/api/simulate/burst")
async def simulate_burst() -> dict:
    teams = {t.team_id: t for t in list_teams()}
    scenarios = [
        ("product-search", "auto", "Summarize our refund window for annual subscriptions."),
        ("product-search", "auto", "Summarize our refund window for annual subscriptions?"),
        (
            "platform-core",
            "auto",
            "Compare distributed consensus trade-offs between Raft and Paxos, and debug a SQL deadlock migration schema.",
        ),
        ("product-search", "auto", "Draft a two-line shipping delay confirmation message."),
        ("platform-core", "auto", "Optimize this PyTorch CUDA kernel for lower memory bandwidth:\n```python\ndef step(x): return x * 2\n```"),
        ("eval-ci", "auto", "Classify sentiment: checkout felt instant today."),
        ("product-search", "auto", "List three onboarding tips for new workspace admins."),
        ("platform-core", "auto", "How do we harden a Kubernetes Terraform module against SSRF vulnerability and regex DoS?"),
    ]

    results = []
    for tid, model, prompt in scenarios:
        team = get_team(tid) or teams[tid]
        payload, _, status_code = await _execute_completion(
            ChatCompletionRequest(model=model, messages=[ChatMessage(role="user", content=prompt)]),
            team,
        )
        results.append(
            {
                "team_id": tid,
                "status_code": status_code,
                "provider": payload.get("gateway", {}).get("selected_provider", "none"),
                "cache_hit": payload.get("gateway", {}).get("cache_hit", False),
            }
        )

    platform_team = get_team("platform-core")
    if platform_team:
        payload, _, status_code = await _execute_completion(
            ChatCompletionRequest(
                model="auto",
                messages=[ChatMessage(role="user", content="Ping status check for failover probe.")],
            ),
            platform_team,
            force_fail_provider="openai-mini",
        )
        results.append(
            {
                "team_id": "platform-core",
                "status_code": status_code,
                "provider": payload.get("gateway", {}).get("selected_provider", "none"),
                "cache_hit": False,
                "simulated_failover": True,
            }
        )

    _sync_circuit_gauges()
    return {"executed": len(results), "results": results}
