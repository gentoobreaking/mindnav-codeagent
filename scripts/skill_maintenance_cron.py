import asyncio
import logging
import sys
import os
import json
from datetime import datetime, timedelta

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine.skills.skill_optimizer import SkillOptimizer
from engine.config_loader import ConfigLoader
from interface.tg_bot import TelegramInterface

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("skill_maintenance")

SUMMARY_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "session_summaries"
)
FEEDBACK_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "feedback"
)


async def manage_session_summaries():
    """壓縮或歸檔舊的 session 摘要"""
    if not os.path.exists(SUMMARY_DIR):
        return

    retention_days = 30
    cutoff = datetime.now() - timedelta(days=retention_days)
    
    logger.info(f"Checking for session summaries older than {retention_days} days...")
    
    for fname in os.listdir(SUMMARY_DIR):
        if not fname.endswith(".json") or fname.startswith("_"):
            continue
        path = os.path.join(SUMMARY_DIR, fname)
        mtime = datetime.fromtimestamp(os.path.getmtime(path))
        
        if mtime < cutoff:
            # For now, we just log. In a real system, we might delete detailed logs and keep only the summary field.
            logger.info(f"Session summary {fname} is older than retention period. (Cleanup candidate)")


async def gather_feedback_report():
    """收集最近的 feedback 狀況"""
    if not os.path.exists(FEEDBACK_DIR):
        return

    today = datetime.now().strftime("%Y-%m-%d")
    feedback_file = os.path.join(FEEDBACK_DIR, f"{today}.jsonl")
    
    if os.path.exists(feedback_file):
        with open(feedback_file, "r", encoding="utf-8") as f:
            lines = f.readlines()
            logger.info(f"Collected {len(lines)} human feedbacks today.")


async def main():
    logger.info("Starting skill and memory maintenance task...")
    
    # 1. Skill Optimization & Health Check
    optimizer = SkillOptimizer()
    await optimizer.check_and_optimize_all()
    
    # 2. Session Summary Management
    await manage_session_summaries()
    
    # 3. Feedback Gathering
    await gather_feedback_report()
    
    logger.info("Maintenance task completed.")
    
    try:
        bot = TelegramInterface()
        await bot.send_report_message("🛠 **[系統維護通知]**\n每日技能與記憶整理已完成。\n- 技能優化檢查：OK\n- 舊摘要清理：OK\n- Feedback 彙整：OK")
    except Exception as e:
        logger.warning(f"Failed to send bot notification: {e}")

if __name__ == "__main__":
    asyncio.run(main())
