from __future__ import annotations

import argparse
import httpx

SCENARIOS = [
    ("sk-gate-search-02", "auto", "Summarize our refund window for annual subscriptions."),
    ("sk-gate-platform-01", "auto", "Summarize our refund window for annual subscriptions?"),
    (
        "sk-gate-platform-01",
        "auto",
        "Compare distributed consensus trade-offs between Raft and Paxos and debug a SQL deadlock migration.",
    ),
    ("sk-gate-search-02", "auto", "Write a concise shipping delay notice."),
    (
        "sk-gate-platform-01",
        "auto",
        "Optimize this PyTorch CUDA tensor kernel:\n```python\ndef fuse(x): return x * 2\n```",
    ),
    ("sk-gate-eval-03", "auto", "Classify sentiment: checkout was fast."),
]


def main() -> None:
    parser = argparse.ArgumentParser(description="Send mixed traffic to a running RouteLLM Gate instance.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8002")
    parser.add_argument("--rounds", type=int, default=2)
    args = parser.parse_args()

    with httpx.Client(base_url=args.base_url, timeout=15.0) as client:
        for r in range(args.rounds):
            for key, model, prompt in SCENARIOS:
                resp = client.post(
                    "/v1/chat/completions",
                    headers={"Authorization": f"Bearer {key}"},
                    json={"model": model, "messages": [{"role": "user", "content": prompt}]},
                )
                gw = resp.json().get("gateway", {})
                print(
                    f"[round {r + 1}] status={resp.status_code} "
                    f"provider={gw.get('selected_provider', 'none')} "
                    f"cache={resp.headers.get('X-Cache', '-')} "
                    f"lat={gw.get('latency_ms', 0)}ms"
                )
        overview = client.get("/api/overview").json()
        print("Overview:", overview)


if __name__ == "__main__":
    main()
