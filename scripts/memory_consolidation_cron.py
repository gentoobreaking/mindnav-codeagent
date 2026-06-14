import asyncio
import logging
import sys
import os
import json
import re
from datetime import datetime, timedelta
from typing import List, Dict, Any

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine.llm_factory import LLMFactory
from engine.config_loader import ConfigLoader
from interface.tg_bot import TelegramInterface

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("memory_consolidation")

SUMMARY_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "session_summaries"
)
WEEKLY_DIR = os.path.join(SUMMARY_DIR, "_weekly")


class MemoryConsolidator:
    def __init__(self):
        self.llm = LLMFactory.get_llm(role="pm", temperature=0.3)
        os.makedirs(WEEKLY_DIR, exist_ok=True)

    async def consolidate_weekly(self):
        logger.info("Starting weekly memory consolidation...")
        
        # 1. Gather session summaries from the last 7 days
        week_ago = datetime.now() - timedelta(days=7)
        summaries = []
        
        if not os.path.exists(SUMMARY_DIR):
            logger.warning(f"Summary directory not found: {SUMMARY_DIR}")
            return

        for fname in os.listdir(SUMMARY_DIR):
            if not fname.endswith(".json") or fname.startswith("_"):
                continue
            path = os.path.join(SUMMARY_DIR, fname)
            
            # Check modification time
            mtime = datetime.fromtimestamp(os.path.getmtime(path))
            if mtime > week_ago:
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        summaries.append(json.load(f))
                except Exception as e:
                    logger.error(f"Failed to read summary {path}: {e}")

        if not summaries:
            logger.info("No session summaries found for the last week.")
            return

        logger.info(f"Consolidating {len(summaries)} session summaries...")

        # 2. Call LLM for weekly summary
        consolidated_text = "\n\n".join([
            f"Task: {s.get('task_name', 'Unknown')}\nSummary: {s.get('summary', '')}\nOutcome: {s.get('outcome', 'Unknown')}"
            for s in summaries
        ])

        prompt = f"""你是一個資深架構師與項目經理。以下是本週所有開發會話的摘要：

{consolidated_text}

請產出一份「週報摘要」，包含以下重點：
1. 本週關鍵決策 (Key Decisions)
2. 技術選型與變更 (Tech Choices)
3. 識別出的重複模式或潛在問題 (Pattern Recognition)
4. 對下週的建議

請以結構化的 JSON 格式輸出。"""

        try:
            response = await self.llm.ainvoke(prompt)
            content = response.content.strip()
            # Try to extract JSON if LLM added markdown backticks
            content = re.sub(r"```json\n?|\n?```", "", content).strip()
            
            weekly_data = json.loads(content)
            weekly_data["start_date"] = week_ago.strftime("%Y-%m-%d")
            weekly_data["end_date"] = datetime.now().strftime("%Y-%m-%d")
            weekly_data["session_count"] = len(summaries)

            # 3. Save weekly report
            year, week, _ = datetime.now().isocalendar()
            report_name = f"{year}-W{week:02d}.json"
            report_path = os.path.join(WEEKLY_DIR, report_name)
            
            with open(report_path, "w", encoding="utf-8") as f:
                json.dump(weekly_data, f, indent=2, ensure_ascii=False)
            
            logger.info(f"Weekly consolidation saved to {report_path}")

            await self._send_telegram_notification(weekly_data)

        except Exception as e:
            logger.error(f"Memory consolidation failed: {e}")

    async def _send_telegram_notification(self, weekly_data: Dict[str, Any]):
        try:
            bot = TelegramInterface()
            key_decisions = weekly_data.get("key_decisions", [])
            tech_choices = weekly_data.get("tech_choices", [])
            patterns = weekly_data.get("patterns", [])
            recommendations = weekly_data.get("recommendations", [])
            session_count = weekly_data.get("session_count", 0)
            start_date = weekly_data.get("start_date", "")
            end_date = weekly_data.get("end_date", "")

            message = f"""📊 **[每週記憶彙整完成]**

📅 {start_date} ~ {end_date}
📁 處理 {session_count} 個開發會話

🔑 **關鍵決策:**
{chr(10).join(f"• {d}" for d in key_decisions) if key_decisions else "無"}

⚙️ **技術選型:**
{chr(10).join(f"• {t}" for t in tech_choices) if tech_choices else "無"}

🔄 **重複模式/問題:**
{chr(10).join(f"• {p}" for p in patterns) if patterns else "無"}

💡 **下週建議:**
{chr(10).join(f"• {r}" for r in recommendations) if recommendations else "無"}"""

            await bot.send_report_message(message)
        except Exception as e:
            logger.warning(f"Failed to send Telegram notification: {e}")


async def main():
    consolidator = MemoryConsolidator()
    await consolidator.consolidate_weekly()
    
    try:
        bot = TelegramInterface()
        await bot.send_report_message("📊 **[每週記憶彙整通知]**\n本週開發會話彙整已完成，週報已產出。\n請參考 `data/session_summaries/_weekly/`。")
    except Exception as e:
        logger.warning(f"Failed to send bot notification: {e}")

if __name__ == "__main__":
    asyncio.run(main())
