# RouteLLM Gate

OpenAI-compatible LLM gateway (`POST /v1/chat/completions`) with complexity-based routing, semantic response caching, Redis Lua token-bucket rate limiting, per-team USD budgets, circuit-breaker failover, Prometheus metrics, and a live operations console.

![RouteLLM Gate ops console](docs/screenshot.png)

## What it does

- **Complexity routing:** Classifies incoming prompts into `simple` (`openai-mini`), `complex` (`anthropic-sonnet`), or explicit caller-pinned targets, while respecting per-team tier restrictions (`product-search` is clamped to fast/local tiers).
- **Semantic cache:** Computes a deterministic 256-dim blake2b n-gram + token cosine embedding with TTL eviction. Near-duplicate requests above the similarity threshold (default `0.90`) return `X-Cache: HIT` at `$0.00000` upstream cost.
- **Token-bucket rate limits:** Uses an atomic Redis Lua script when `REDIS_URL` is reachable, with a thread-safe in-memory fallback for single-node local runs. Exhausted buckets return `HTTP 429` with `Retry-After`.
- **Per-team budgets:** Tracks cumulative spend per API key in SQLite WAL (`platform-core`, `product-search`, `eval-ci`) and blocks further requests with `HTTP 402` once a team reaches its cap.
- **Circuit breakers & failover:** Tracks consecutive upstream failures per provider (`closed` -> `open` -> `half_open`). Tripped providers are skipped automatically so traffic fails over to the next healthy tier without dropping the caller's request.
- **Observability:** Persists structured request traces (`GET /api/traces`) and exposes Prometheus counters, gauges, and histograms at `GET /metrics`.

## Simulation vs. live mode

By default `ROUTELLM_MODE=simulate` runs a deterministic offline upstream adapter so routing, caching, budgets, rate limits, and 503 failover can be tested and benchmarked with zero API keys or spend. Set `ROUTELLM_MODE=live` alongside `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, or `OLLAMA_BASE_URL` (see `.env.example`) to forward real completions.

## Architecture

```
Client / SDK (Authorization: Bearer sk-gate-...)
  │
  ▼
POST /v1/chat/completions (FastAPI)
  ├── Budget guard (SQLite WAL) ──────────────► HTTP 402
  ├── Token bucket (Redis Lua / in-memory) ───► HTTP 429
  ├── Semantic cache (cosine >= 0.90, TTL) ───► HTTP 200 (X-Cache: HIT)
  ├── Complexity router + team tier policy
  └── Circuit-breaker failover loop
        ├── openai-mini (gpt-4o-mini)
        ├── anthropic-sonnet (claude-sonnet-4)
        └── ollama-local (llama3.2:8b)
  │
  ▼
SQLite trace ledger + Prometheus /metrics ──► React Ops Console / Grafana
```

## Quick start (local)

Requirements: Python 3.10+ (`uv` recommended) and Node.js 18+.

```powershell
# Backend
uv venv .venv --python 3.10
uv pip install --python .venv\Scripts\python.exe -e ".[dev]"
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8002

# Frontend (separate terminal)
cd frontend
npm install
npm run dev
```

Open `http://localhost:5175` and click **Simulate traffic** to populate mixed routing, cache hit, and failover traces, or run the CLI traffic script:

```powershell
.venv\Scripts\python.exe scripts/simulate_traffic.py --rounds 2
```

## Docker Compose (with Redis, Prometheus, Grafana)

```powershell
docker compose up --build
```

- Ops Console: `http://localhost:5175`
- Gateway API & `/metrics`: `http://localhost:8002`
- Prometheus: `http://localhost:9090`
- Grafana: `http://localhost:3000` (default login `admin` / `admin`)

## Tests

```powershell
.venv\Scripts\python.exe -m pytest backend/tests -v
```

Covers authentication (`401`), complexity routing, semantic cache near-duplicate hits, burst token-bucket enforcement (`429`), team budget enforcement (`402`), circuit-breaker open/failover/reset lifecycle, and Prometheus `/metrics` export.
