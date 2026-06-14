import os
import json
import logging
import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).parent.parent / "data"
OUTCOMES_DIR = DATA_DIR / "outcomes"
SUMMARIES_DIR = DATA_DIR / "session_summaries"

# Estimated tokens per iteration (since actual token counts are not stored)
TOKENS_PER_ITERATION_INPUT = 750
TOKENS_PER_ITERATION_OUTPUT = 250

# Provider pricing in USD per 1K tokens (source: provider published rates)
MODEL_PRICING: Dict[str, Dict[str, float]] = {
    "nvidia:minimaxai/minimax-m2.7": {"input": 0.0004, "output": 0.0012},
    "nvidia:deepseek-ai/deepseek-v4-flash": {"input": 0.0002, "output": 0.0006},
    "nvidia:deepseek-ai/deepseek-v4-pro": {"input": 0.0008, "output": 0.0024},
    "nvidia:mistralai/mistral-medium-3.5-128b": {"input": 0.0006, "output": 0.0018},
    "nvidia:meta/llama-4-maverick-17b-128e-instruct": {"input": 0.0003, "output": 0.0009},
    "nvidia:moonshotai/kimi-k2.6": {"input": 0.0005, "output": 0.0015},
    "nvidia:google/gemma-3n-e4b-it": {"input": 0.00015, "output": 0.00045},
    "nvidia:qwen/qwen3-coder-480b-a35b-instruct": {"input": 0.0004, "output": 0.0012},
}

DEFAULT_MODEL = "nvidia:minimaxai/minimax-m2.7"
DEFAULT_PRICING = {"input": 0.0004, "output": 0.0012}


def _load_jsonl(filepath: Path) -> List[dict]:
    if not filepath.exists():
        return []
    rows = []
    with open(filepath) as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return rows


def _estimate_tokens(iteration_count: int) -> Dict[str, int]:
    return {
        "input": iteration_count * TOKENS_PER_ITERATION_INPUT,
        "output": iteration_count * TOKENS_PER_ITERATION_OUTPUT,
    }


def _estimate_cost(input_tokens: int, output_tokens: int, model: str = DEFAULT_MODEL) -> float:
    pricing = MODEL_PRICING.get(model, DEFAULT_PRICING)
    input_cost = (input_tokens / 1000) * pricing["input"]
    output_cost = (output_tokens / 1000) * pricing["output"]
    return round(input_cost + output_cost, 6)


def compute_session_analytics(days: int = 30) -> Dict[str, Any]:
    cutoff = datetime.datetime.now() - datetime.timedelta(days=days)

    daily_buckets: Dict[str, Dict] = {}
    model_stats: Dict[str, Dict] = {}
    total_sessions = 0
    total_input_tokens = 0
    total_output_tokens = 0
    total_cost = 0.0
    total_cache_hit = 0
    success_count = 0
    error_count = 0

    for fp in sorted(OUTCOMES_DIR.glob("*.jsonl")):
        try:
            file_date = datetime.datetime.strptime(fp.stem, "%Y-%m-%d")
            if file_date < cutoff:
                continue
        except ValueError:
            pass
        rows = _load_jsonl(fp)
        for row in rows:
            ts = row.get("timestamp", "")
            try:
                dt = datetime.datetime.fromisoformat(ts)
            except (ValueError, TypeError):
                dt = datetime.datetime.now()

            day_key = dt.strftime("%Y-%m-%d")
            if day_key not in daily_buckets:
                daily_buckets[day_key] = {
                    "date": day_key,
                    "session_count": 0,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "cost": 0.0,
                    "cache_hit": 0,
                    "success_count": 0,
                    "error_count": 0,
                    "iteration_count": 0,
                }

            bucket = daily_buckets[day_key]
            bucket["session_count"] += 1
            total_sessions += 1

            iterations = row.get("iteration_count", 1) or 1
            bucket["iteration_count"] += iterations
            tokens = _estimate_tokens(iterations)
            bucket["input_tokens"] += tokens["input"]
            bucket["output_tokens"] += tokens["output"]
            total_input_tokens += tokens["input"]
            total_output_tokens += tokens["output"]

            model_key = row.get("model", DEFAULT_MODEL)
            cost = _estimate_cost(tokens["input"], tokens["output"], model_key)
            bucket["cost"] += cost
            total_cost += cost

            status = row.get("status", "")
            if status == "success":
                bucket["success_count"] += 1
                success_count += 1
            elif status in ("failed", "error", "cancelled"):
                bucket["error_count"] += 1
                error_count += 1

            if model_key not in model_stats:
                model_stats[model_key] = {
                    "model": model_key,
                    "sessions": 0,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "cost": 0.0,
                    "iteration_count": 0,
                }
            ms = model_stats[model_key]
            ms["sessions"] += 1
            ms["input_tokens"] += tokens["input"]
            ms["output_tokens"] += tokens["output"]
            ms["cost"] += cost
            ms["iteration_count"] += iterations

    daily = sorted(daily_buckets.values(), key=lambda x: x["date"])

    summary = {
        "total_sessions": total_sessions,
        "total_input_tokens": total_input_tokens,
        "total_output_tokens": total_output_tokens,
        "total_cost": round(total_cost, 4),
        "cache_hit_rate": round(total_cache_hit / max(total_sessions, 1), 4),
        "success_rate": round(success_count / max(total_sessions, 1), 3),
        "error_count": error_count,
        "days": days,
    }

    return {
        "summary": summary,
        "daily": daily,
        "models": sorted(model_stats.values(), key=lambda x: x["cost"], reverse=True),
    }
