from __future__ import annotations

import hashlib
import threading
import time
from dataclasses import dataclass, field
from typing import Tuple

import httpx

from .config import (
    ANTHROPIC_API_KEY,
    CB_FAILURE_THRESHOLD,
    CB_RECOVERY_SECONDS,
    MODE,
    OLLAMA_BASE_URL,
    OPENAI_API_KEY,
)
from .schemas import CircuitState, ProviderStatus


@dataclass
class ProviderSpec:
    name: str
    tier: str
    model: str
    input_cost_per_1k: float
    output_cost_per_1k: float
    base_latency_ms: float
    circuit_state: CircuitState = CircuitState.CLOSED
    consecutive_failures: int = 0
    opened_at: float = 0.0
    simulated_outage: bool = False
    total_requests: int = 0
    total_failures: int = 0
    probe_in_flight: bool = False
    latency_history: list[float] = field(default_factory=list)


class ProviderRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.providers: dict[str, ProviderSpec] = {
            "openai-mini": ProviderSpec(
                name="openai-mini",
                tier="fast",
                model="gpt-4o-mini",
                input_cost_per_1k=0.00015,
                output_cost_per_1k=0.00060,
                base_latency_ms=115.0,
            ),
            "anthropic-sonnet": ProviderSpec(
                name="anthropic-sonnet",
                tier="reasoning",
                model="claude-sonnet-4",
                input_cost_per_1k=0.00300,
                output_cost_per_1k=0.01500,
                base_latency_ms=265.0,
            ),
            "ollama-local": ProviderSpec(
                name="ollama-local",
                tier="local",
                model="llama3.2:8b",
                input_cost_per_1k=0.00002,
                output_cost_per_1k=0.00004,
                base_latency_ms=175.0,
            ),
        }

    def can_attempt(self, name: str) -> bool:
        with self._lock:
            spec = self.providers[name]
            if spec.circuit_state == CircuitState.OPEN:
                if (time.time() - spec.opened_at) >= CB_RECOVERY_SECONDS:
                    spec.circuit_state = CircuitState.HALF_OPEN
                    spec.probe_in_flight = True
                    return True
                return False
            if spec.circuit_state == CircuitState.HALF_OPEN:
                if spec.probe_in_flight:
                    return False
                spec.probe_in_flight = True
                return True
            return True

    def record_success(self, name: str, latency_ms: float) -> None:
        with self._lock:
            spec = self.providers[name]
            spec.total_requests += 1
            spec.consecutive_failures = 0
            spec.circuit_state = CircuitState.CLOSED
            spec.probe_in_flight = False
            spec.latency_history.append(latency_ms)
            if len(spec.latency_history) > 100:
                spec.latency_history.pop(0)

    def record_failure(self, name: str) -> None:
        with self._lock:
            spec = self.providers[name]
            spec.total_requests += 1
            spec.total_failures += 1
            spec.consecutive_failures += 1
            was_half_open = spec.circuit_state == CircuitState.HALF_OPEN
            spec.probe_in_flight = False
            if was_half_open or spec.consecutive_failures >= CB_FAILURE_THRESHOLD:
                spec.circuit_state = CircuitState.OPEN
                spec.opened_at = time.time()

    def set_outage(self, name: str, enabled: bool) -> None:
        with self._lock:
            self.providers[name].simulated_outage = enabled

    def reset_circuit(self, name: str) -> None:
        with self._lock:
            spec = self.providers[name]
            spec.circuit_state = CircuitState.CLOSED
            spec.consecutive_failures = 0
            spec.opened_at = 0.0
            spec.probe_in_flight = False

    def status_list(self) -> list[ProviderStatus]:
        with self._lock:
            out: list[ProviderStatus] = []
            for spec in self.providers.values():
                if spec.circuit_state == CircuitState.OPEN and (time.time() - spec.opened_at) >= CB_RECOVERY_SECONDS:
                    spec.circuit_state = CircuitState.HALF_OPEN
                avg_lat = round(sum(spec.latency_history) / len(spec.latency_history), 1) if spec.latency_history else spec.base_latency_ms
                out.append(
                    ProviderStatus(
                        name=spec.name,
                        tier=spec.tier,
                        model=spec.model,
                        input_cost_per_1k=spec.input_cost_per_1k,
                        output_cost_per_1k=spec.output_cost_per_1k,
                        circuit_state=spec.circuit_state,
                        consecutive_failures=spec.consecutive_failures,
                        simulated_outage=spec.simulated_outage,
                        total_requests=spec.total_requests,
                        total_failures=spec.total_failures,
                        avg_latency_ms=avg_lat,
                    )
                )
            return out

    async def invoke(
        self, name: str, prompt: str, max_tokens: int
    ) -> Tuple[str, int, int, float]:
        spec = self.providers[name]
        if spec.simulated_outage:
            raise RuntimeError(f"{name}: simulated HTTP 503 upstream outage")

        if MODE == "live":
            t0 = time.perf_counter()
            if name == "openai-mini":
                if not OPENAI_API_KEY:
                    raise RuntimeError("openai-mini: OPENAI_API_KEY is not configured in live mode")
                async with httpx.AsyncClient(timeout=20.0) as client:
                    r = await client.post(
                        "https://api.openai.com/v1/chat/completions",
                        headers={"Authorization": f"Bearer {OPENAI_API_KEY}"},
                        json={
                            "model": spec.model,
                            "messages": [{"role": "user", "content": prompt}],
                            "max_tokens": max_tokens,
                        },
                    )
                    r.raise_for_status()
                    data = r.json()
                    text = data["choices"][0]["message"]["content"]
                    usage = data.get("usage", {})
                    return (
                        text,
                        int(usage.get("prompt_tokens", max(4, len(prompt.split())))),
                        int(usage.get("completion_tokens", max(8, len(text.split())))),
                        round((time.perf_counter() - t0) * 1000.0, 2),
                    )
            if name == "anthropic-sonnet":
                if not ANTHROPIC_API_KEY:
                    raise RuntimeError("anthropic-sonnet: ANTHROPIC_API_KEY is not configured in live mode")
                async with httpx.AsyncClient(timeout=20.0) as client:
                    r = await client.post(
                        "https://api.anthropic.com/v1/messages",
                        headers={
                            "x-api-key": ANTHROPIC_API_KEY,
                            "anthropic-version": "2023-06-01",
                        },
                        json={
                            "model": "claude-sonnet-4-20250514",
                            "max_tokens": max_tokens,
                            "messages": [{"role": "user", "content": prompt}],
                        },
                    )
                    r.raise_for_status()
                    data = r.json()
                    text = data["content"][0]["text"]
                    usage = data.get("usage", {})
                    return (
                        text,
                        int(usage.get("input_tokens", max(4, len(prompt.split())))),
                        int(usage.get("output_tokens", max(8, len(text.split())))),
                        round((time.perf_counter() - t0) * 1000.0, 2),
                    )
            if name == "ollama-local":
                async with httpx.AsyncClient(timeout=20.0) as client:
                    r = await client.post(
                        f"{OLLAMA_BASE_URL}/api/generate",
                        json={"model": spec.model, "prompt": prompt, "stream": False},
                    )
                    r.raise_for_status()
                    data = r.json()
                    text = data.get("response", "")
                    return (
                        text,
                        int(data.get("prompt_eval_count", max(4, len(prompt.split())))),
                        int(data.get("eval_count", max(8, len(text.split())))),
                        round((time.perf_counter() - t0) * 1000.0, 2),
                    )

        digest = hashlib.sha256(f"{name}:{prompt}".encode()).digest()
        jitter = (digest[0] / 255.0 - 0.5) * 40.0
        prompt_tokens = max(8, int(len(prompt.split()) * 1.35))
        completion_tokens = min(max_tokens, 36 + (digest[1] % 95))
        latency_ms = round(max(24.0, spec.base_latency_ms + jitter), 2)
        snippet = prompt.strip().replace("\n", " ")[:72]
        reply = (
            f"[{spec.model} via {name}] Processed request: \"{snippet}\". "
            f"Summary: concise engineering response generated under RouteLLM Gate telemetry "
            f"({prompt_tokens} in / {completion_tokens} out tokens)."
        )
        return reply, prompt_tokens, completion_tokens, latency_ms

    def compute_cost(self, name: str, prompt_tokens: int, completion_tokens: int) -> float:
        spec = self.providers[name]
        return round(
            (prompt_tokens / 1000.0) * spec.input_cost_per_1k
            + (completion_tokens / 1000.0) * spec.output_cost_per_1k,
            6,
        )

    def baseline_frontier_cost(self, prompt_tokens: int, completion_tokens: int) -> float:
        return self.compute_cost("anthropic-sonnet", prompt_tokens, completion_tokens)
