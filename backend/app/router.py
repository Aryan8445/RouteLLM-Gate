from __future__ import annotations

import re
from typing import Tuple

COMPLEX_PATTERNS = re.compile(
    r"\b(architect|algorithm|proof|theorem|optimize|benchmark|compare|trade-?off|refactor|"
    r"kubernetes|terraform|distributed|consensus|concurrency|deadlock|sql|schema|migration|"
    r"security|vulnerability|regex|shader|glsl|pytorch|cuda|fine-?tune|evaluation|debug|traceback)\b",
    re.IGNORECASE,
)


def classify_prompt(prompt: str, requested_model: str = "auto") -> Tuple[str, str, list[str]]:
    """Return (complexity, reason, ordered_provider_chain)."""
    req = requested_model.strip().lower()
    if req in ("openai-mini", "gpt-4o-mini"):
        return "explicit", "Caller pinned fast tier (gpt-4o-mini).", ["openai-mini", "ollama-local", "anthropic-sonnet"]
    if req in ("anthropic-sonnet", "claude-sonnet"):
        return "explicit", "Caller pinned reasoning tier (claude-sonnet).", ["anthropic-sonnet", "openai-mini", "ollama-local"]
    if req in ("ollama-local", "llama3.2"):
        return "explicit", "Caller pinned local tier (llama3.2).", ["ollama-local", "openai-mini", "anthropic-sonnet"]

    tokens_est = max(1, len(prompt.split()))
    has_code = "```" in prompt or "def " in prompt or "class " in prompt or "{" in prompt
    keyword_hits = len(COMPLEX_PATTERNS.findall(prompt))

    if has_code or keyword_hits >= 2 or tokens_est >= 45:
        reasons = []
        if has_code:
            reasons.append("code block")
        if keyword_hits >= 2:
            reasons.append(f"{keyword_hits} technical terms")
        if tokens_est >= 45:
            reasons.append(f"{tokens_est} words")
        return (
            "complex",
            f"Routed to reasoning tier ({', '.join(reasons)}).",
            ["anthropic-sonnet", "openai-mini", "ollama-local"],
        )

    return (
        "simple",
        f"Short low-complexity prompt ({tokens_est} words); routed to fast low-cost tier.",
        ["openai-mini", "ollama-local", "anthropic-sonnet"],
    )
