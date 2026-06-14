import os
import json
import logging
import datetime
from typing import List, Dict, Any
from langchain_core.messages import BaseMessage
from engine.llm_factory import LLMFactory
from engine.config_loader import ConfigLoader

logger = logging.getLogger(__name__)

SUMMARY_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "data", "session_summaries"
)


class SessionSummarizer:
    def __init__(self):
        self.llm = LLMFactory.get_llm(role="pm", temperature=0)
        policy = ConfigLoader.load_config().get("memory_policy", {})
        self.summary_token_budget = policy.get("summary_token_budget", 300)
        self.enabled = policy.get("cross_session_memory", {}).get("enabled", True)
        os.makedirs(SUMMARY_DIR, exist_ok=True)

    async def summarize(self, messages: List[BaseMessage]) -> Dict[str, Any]:
        if not messages or not self.enabled:
            return {}

        content = "\n".join([f"{m.type}: {m.content[:2000]}" for m in messages if m.content])

        prompt = f"""你是一個 session 摘要專家。請總結以下對話，輸出 JSON（嚴格 JSON，不要其他文字）：

{{
  "overview": "一句話概括這次 session 在做什麼",
  "decisions": ["關鍵決策 1", "關鍵決策 2"],
  "outcomes": ["具體成果 1", "具體成果 2"],
  "tech_choices": ["技術選型 1"],
  "pending": ["未完成/待辦事項"]
}}

請保持每項簡潔（<{self.summary_token_budget} tokens 總和）。
對話內容：
{content}"""

        response = await self.llm.ainvoke(prompt)
        raw = response.content.strip()
        raw = raw.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            logger.warning(f"Summary JSON parse failed, falling back to text: {raw[:200]}")
            return {"overview": raw[:500], "decisions": [], "outcomes": [], "tech_choices": [], "pending": []}

    def persist(self, summary: Dict[str, Any], thread_id: str):
        if not summary:
            return
        today = datetime.date.today().isoformat()
        path = os.path.join(SUMMARY_DIR, f"{today}.jsonl")
        entry = {
            "timestamp": datetime.datetime.now().isoformat(),
            "thread_id": thread_id,
            "summary": summary,
        }
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        logger.info(f"Session summary persisted for thread {thread_id}")

    def get_recent_summaries(self, days: int = 7) -> List[Dict[str, Any]]:
        results = []
        cutoff = (datetime.date.today() - datetime.timedelta(days=days)).isoformat()
        if not os.path.isdir(SUMMARY_DIR):
            return results
        for fname in sorted(os.listdir(SUMMARY_DIR), reverse=True):
            if fname.endswith(".jsonl") and fname.replace(".jsonl", "") >= cutoff:
                path = os.path.join(SUMMARY_DIR, fname)
                with open(path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line:
                            try:
                                results.append(json.loads(line))
                            except json.JSONDecodeError:
                                continue
        return results
