from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.getenv("ROUTELLM_DATA_DIR", str(BASE_DIR / "data")))
DB_PATH = DATA_DIR / "gateway.db"

MODE = os.getenv("ROUTELLM_MODE", "simulate").lower()
REDIS_URL = os.getenv("REDIS_URL", "")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")

CACHE_SIMILARITY_THRESHOLD = float(os.getenv("CACHE_SIMILARITY_THRESHOLD", "0.90"))
CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "1800"))

CB_FAILURE_THRESHOLD = int(os.getenv("CB_FAILURE_THRESHOLD", "2"))
CB_RECOVERY_SECONDS = int(os.getenv("CB_RECOVERY_SECONDS", "20"))

DATA_DIR.mkdir(parents=True, exist_ok=True)
