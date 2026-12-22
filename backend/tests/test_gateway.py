from __future__ import annotations

import importlib
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("ROUTELLM_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ROUTELLM_MODE", "simulate")
    monkeypatch.setenv("REDIS_URL", "")
    monkeypatch.setenv("CB_FAILURE_THRESHOLD", "2")
    monkeypatch.setenv("CB_RECOVERY_SECONDS", "60")

    import backend.app.config as cfg
    import backend.app.storage as storage
    import backend.app.main as main

    importlib.reload(cfg)
    importlib.reload(storage)
    importlib.reload(main)

    with TestClient(main.app) as tc:
        yield tc


def _headers(api_key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {api_key}"}


def test_health_and_auth_required(client: TestClient) -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["mode"] == "simulate"

    unauth = client.post(
        "/v1/chat/completions",
        json={"model": "auto", "messages": [{"role": "user", "content": "Hello"}]},
    )
    assert unauth.status_code == 401


def test_complexity_routing_simple_vs_complex(client: TestClient) -> None:
    simple = client.post(
        "/v1/chat/completions",
        headers=_headers("sk-gate-platform-01"),
        json={"model": "auto", "messages": [{"role": "user", "content": "What is our refund policy?"}]},
    )
    assert simple.status_code == 200
    assert simple.json()["gateway"]["complexity"] == "simple"
    assert simple.json()["gateway"]["selected_provider"] == "openai-mini"

    complex_req = client.post(
        "/v1/chat/completions",
        headers=_headers("sk-gate-platform-01"),
        json={
            "model": "auto",
            "messages": [
                {
                    "role": "user",
                    "content": "Compare Raft vs Paxos consensus trade-offs and debug this SQL deadlock migration schema.",
                }
            ],
        },
    )
    assert complex_req.status_code == 200
    assert complex_req.json()["gateway"]["complexity"] == "complex"
    assert complex_req.json()["gateway"]["selected_provider"] == "anthropic-sonnet"


def test_semantic_cache_hit_on_near_duplicate(client: TestClient) -> None:
    h = _headers("sk-gate-platform-01")
    first = client.post(
        "/v1/chat/completions",
        headers=h,
        json={"model": "auto", "messages": [{"role": "user", "content": "Summarize our refund window for annual plans."}]},
    )
    assert first.status_code == 200
    assert first.headers["X-Cache"] == "MISS"

    second = client.post(
        "/v1/chat/completions",
        headers=h,
        json={"model": "auto", "messages": [{"role": "user", "content": "Summarize our refund window for annual plans?"}]},
    )
    assert second.status_code == 200
    assert second.headers["X-Cache"] == "HIT"
    assert second.json()["gateway"]["cache_hit"] is True
    assert second.json()["gateway"]["cost_usd"] == 0.0


def test_rate_limiter_returns_429_on_burst(client: TestClient) -> None:
    upd = client.patch(
        "/api/teams/product-search",
        json={"rpm_limit": 2, "burst_capacity": 2},
    )
    assert upd.status_code == 200

    h = _headers("sk-gate-search-02")
    codes = []
    for i in range(4):
        r = client.post(
            "/v1/chat/completions",
            headers=h,
            json={"model": "auto", "messages": [{"role": "user", "content": f"Unique burst test query number {i} alpha"}]},
        )
        codes.append(r.status_code)
    assert 429 in codes
    assert codes.count(200) == 2


def test_team_budget_enforcement_returns_402(client: TestClient) -> None:
    upd = client.patch("/api/teams/eval-ci", json={"monthly_budget_usd": 0.0001, "reset_spend": True})
    assert upd.status_code == 200

    h = _headers("sk-gate-eval-03")
    first = client.post(
        "/v1/chat/completions",
        headers=h,
        json={
            "model": "anthropic-sonnet",
            "messages": [{"role": "user", "content": "Generate a long architectural breakdown for budget depletion."}],
        },
    )
    assert first.status_code == 200

    second = client.post(
        "/v1/chat/completions",
        headers=h,
        json={"model": "auto", "messages": [{"role": "user", "content": "Second request should hit 402."}]},
    )
    assert second.status_code == 402
    assert second.json()["error"]["code"] == "budget_exceeded"


def test_circuit_breaker_opens_and_fails_over(client: TestClient) -> None:
    tog = client.patch("/api/providers/openai-mini", json={"simulated_outage": True})
    assert tog.status_code == 200

    h = _headers("sk-gate-platform-01")
    r1 = client.post(
        "/v1/chat/completions",
        headers=h,
        json={"model": "auto", "messages": [{"role": "user", "content": "First failover probe message omega"}]},
    )
    assert r1.status_code == 200
    assert r1.json()["gateway"]["selected_provider"] == "ollama-local"
    assert "openai-mini:error" in r1.json()["gateway"]["failover_attempts"]

    r2 = client.post(
        "/v1/chat/completions",
        headers=h,
        json={"model": "auto", "messages": [{"role": "user", "content": "Second failover probe message sigma"}]},
    )
    assert r2.status_code == 200
    assert r2.json()["gateway"]["selected_provider"] == "ollama-local"

    providers = {p["name"]: p for p in client.get("/api/providers").json()}
    assert providers["openai-mini"]["circuit_state"] == "open"

    r3 = client.post(
        "/v1/chat/completions",
        headers=h,
        json={"model": "auto", "messages": [{"role": "user", "content": "Third probe skips open circuit tau"}]},
    )
    assert r3.status_code == 200
    assert "openai-mini:circuit_open" in r3.json()["gateway"]["failover_attempts"]

    reset = client.patch("/api/providers/openai-mini", json={"simulated_outage": False, "reset_circuit": True})
    assert reset.status_code == 200
    assert reset.json()["circuit_state"] == "closed"


def test_prometheus_metrics_and_overview(client: TestClient) -> None:
    client.post(
        "/v1/chat/completions",
        headers=_headers("sk-gate-platform-01"),
        json={"model": "auto", "messages": [{"role": "user", "content": "Metrics smoke test prompt"}]},
    )
    ov = client.get("/api/overview")
    assert ov.status_code == 200
    assert ov.json()["total_requests"] == 1
    assert ov.json()["total_saved_usd"] >= 0.0

    m = client.get("/metrics")
    assert m.status_code == 200
    assert "routellm_requests_total" in m.text
    assert "routellm_circuit_state" in m.text
