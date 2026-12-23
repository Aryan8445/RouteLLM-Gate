from __future__ import annotations

import hashlib
import re
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np

from .config import CACHE_SIMILARITY_THRESHOLD, CACHE_TTL_SECONDS

DIM = 256
_NUMERIC_LITERAL_RE = re.compile(r"\b[a-z]*\d+[a-z0-9.-]*\b", re.IGNORECASE)


def _extract_literals(text: str) -> tuple[str, ...]:
    return tuple(sorted(set(m.lower() for m in _NUMERIC_LITERAL_RE.findall(text))))


def _embed(text: str) -> np.ndarray:
    norm = re.sub(r"[^a-z0-9\s]", " ", text.lower())
    words = norm.split()
    vec = np.zeros(DIM, dtype=np.float32)
    features = list(words)
    joined = " ".join(words)
    for i in range(max(0, len(joined) - 2)):
        features.append(joined[i : i + 3])
    if not features:
        return vec
    for feat in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=4).digest()
        idx = int.from_bytes(digest[:2], "little") % DIM
        sign = 1.0 if digest[2] & 1 else -1.0
        weight = 2.0 if len(feat) > 3 else 1.0
        vec[idx] += sign * weight
    n = float(np.linalg.norm(vec))
    return vec / n if n > 0 else vec


@dataclass
class CacheEntry:
    key: str
    scope: str
    literals: tuple[str, ...]
    vector: np.ndarray
    response_text: str
    model: str
    provider: str
    created_at: float
    prompt_preview: str


class SemanticCache:
    def __init__(
        self,
        threshold: float = CACHE_SIMILARITY_THRESHOLD,
        ttl_seconds: int = CACHE_TTL_SECONDS,
        max_entries: int = 500,
    ):
        self.threshold = threshold
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self._lock = threading.Lock()
        self._entries: OrderedDict[str, CacheEntry] = OrderedDict()

    def _evict_expired(self) -> None:
        now = time.time()
        expired = [k for k, e in self._entries.items() if (now - e.created_at) >= self.ttl_seconds]
        for k in expired:
            self._entries.pop(k, None)

    def lookup(self, prompt: str, scope: str = "global") -> Tuple[Optional[CacheEntry], float]:
        qvec = _embed(prompt)
        if float(np.linalg.norm(qvec)) == 0:
            return None, 0.0
        q_literals = _extract_literals(prompt)
        with self._lock:
            self._evict_expired()
            best_entry: Optional[CacheEntry] = None
            best_sim = 0.0
            for entry in self._entries.values():
                if entry.scope != scope:
                    continue
                if entry.literals != q_literals:
                    continue
                sim = float(np.dot(qvec, entry.vector))
                if sim > best_sim:
                    best_sim = sim
                    best_entry = entry
            if best_entry is not None and best_sim >= self.threshold:
                self._entries.move_to_end(best_entry.key)
                return best_entry, round(best_sim, 3)
            return None, round(best_sim, 3)

    def store(self, prompt: str, response_text: str, model: str, provider: str, scope: str = "global") -> None:
        vec = _embed(prompt)
        if float(np.linalg.norm(vec)) == 0:
            return
        key = hashlib.blake2b(f"{scope}:{prompt}".encode("utf-8"), digest_size=12).hexdigest()
        entry = CacheEntry(
            key=key,
            scope=scope,
            literals=_extract_literals(prompt),
            vector=vec,
            response_text=response_text,
            model=model,
            provider=provider,
            created_at=time.time(),
            prompt_preview=prompt[:80],
        )
        with self._lock:
            self._evict_expired()
            self._entries[key] = entry
            self._entries.move_to_end(key)
            while len(self._entries) > self.max_entries:
                self._entries.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def size(self) -> int:
        with self._lock:
            self._evict_expired()
            return len(self._entries)
