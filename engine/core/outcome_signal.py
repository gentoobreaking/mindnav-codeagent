import os
import json
import logging
import datetime
from typing import List, Optional, Literal, Dict, Any
from dataclasses import dataclass, field, asdict
from engine.helpers import get_message_content

logger = logging.getLogger(__name__)

OUTCOME_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "data", "outcomes"
)


@dataclass
class OutcomeSignal:
    status: Literal["success", "failure", "partial"]
    summary: str = ""
    iteration_count: int = 0
    had_errors: bool = False
    finished_by: Literal["PM", "Supervisor", "iteration_limit", "error"] = "Supervisor"
    skills_used: List[str] = field(default_factory=list)
    last_sender: str = ""
    thread_id: str = "unknown"
    timestamp: str = ""

    @classmethod
    def from_state(cls, state: dict, finished_by: str, summary: str = "") -> "OutcomeSignal":
        messages = state.get("messages", [])
        last_msg = messages[-1] if messages else None
        last_content = get_message_content(last_msg) if last_msg else ""

        had_errors = any(
            kw in (getattr(m, "content", "") or "").lower()
            for m in messages
            if get_message_content(m)
            for kw in ["error", "exception", "失敗", "錯誤", "crash", "traceback"]
        )

        status: Literal["success", "failure", "partial"]
        if finished_by == "PM" and "FINISHED" in last_content:
            status = "success"
        elif finished_by == "error":
            status = "failure"
        elif finished_by == "iteration_limit":
            status = "partial"
        else:
            status = "partial"

        return cls(
            status=status,
            summary=summary or last_content[:200] if last_content else "",
            iteration_count=state.get("iteration_count", 0),
            had_errors=had_errors,
            finished_by=finished_by,
            skills_used=state.get("skills_used", []),
            last_sender=state.get("sender", ""),
            thread_id=state.get("thread_id", "unknown"),
            timestamp=datetime.datetime.now().isoformat(),
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def persist(self):
        os.makedirs(OUTCOME_DIR, exist_ok=True)
        today = datetime.date.today().isoformat()
        path = os.path.join(OUTCOME_DIR, f"{today}.jsonl")
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(self.to_dict(), ensure_ascii=False) + "\n")
        logger.info(f"OutcomeSignal persisted: {self.status} (thread={self.thread_id})")
