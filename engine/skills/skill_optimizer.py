import os
import re
import logging
import yaml
from datetime import datetime
from typing import List, Dict, Any, Optional
from engine.llm_factory import LLMFactory
from engine.config_loader import ConfigLoader
from engine.skills.manager import SkillManager
from interface.tg_bot import TelegramInterface

logger = logging.getLogger(__name__)

AUTO_SKILL_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills", "auto"
)


class SkillOptimizer:
    def __init__(self):
        self.llm = LLMFactory.get_llm(role="pm", temperature=0.2)
        config = ConfigLoader.load_config().get("skill_optimization", {})
        self.enabled = config.get("enabled", True)
        self.min_usage_optimize = config.get("min_usage_for_optimize", 5)
        self.min_usage_promote = config.get("min_usage_for_promote", 10)
        
        # Cron/Maintenance config
        cron_config = ConfigLoader.load_config().get("maintenance_cron", {})
        self.deprecation_days = cron_config.get("archive_after_days", 90)
        self.stale_days = cron_config.get("stale_after_days", 30)

    async def check_and_optimize_all(self):
        if not self.enabled:
            return
        
        if not os.path.isdir(AUTO_SKILL_DIR):
            return

        for fname in os.listdir(AUTO_SKILL_DIR):
            if not fname.endswith(".md") or fname.startswith("_"):
                continue
            path = os.path.join(AUTO_SKILL_DIR, fname)
            await self.check_and_optimize_file(path)

    async def check_and_optimize_file(self, path: str):
        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()

            m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)", content, re.DOTALL)
            if not m:
                return

            frontmatter_raw = m.group(1)
            body = m.group(2)
            fp = yaml.safe_load(frontmatter_raw) or {}
            
            usage_count = fp.get("usage_count", 0)
            success_rate = fp.get("success_rate", 1.0)
            name = fp.get("name", os.path.splitext(os.path.basename(path))[0])
            
            # 1. Check for optimization (Low success rate)
            if usage_count >= self.min_usage_optimize and success_rate < 0.7:
                logger.info(f"Triggering optimization for skill '{name}' (success_rate={success_rate})")
                await self._optimize_skill(path, fp, body)
                return

            # 2. Check for promotion (High success rate)
            if usage_count >= self.min_usage_promote and success_rate > 0.95:
                if fp.get("type") != "trusted":
                    logger.info(f"Skill '{name}' is a candidate for promotion to trusted!")
                    fp["type"] = "trusted"
                    self._save_skill(path, fp, body)
                return

            # 3. Check for Inactivity (Stale/Archive)
            last_used_val = fp.get("last_used")
            if last_used_val:
                if isinstance(last_used_val, str):
                    last_used = datetime.strptime(last_used_val, "%Y-%m-%d")
                else:
                    last_used = datetime.combine(last_used_val, datetime.min.time())
                
                days_idle = (datetime.now() - last_used).days
                
                # Archive
                if days_idle > self.deprecation_days:
                    logger.info(f"Skill '{name}' is deprecated ({days_idle} days idle). Archiving.")
                    SkillManager.archive_old_version(name, content, fp.get("version", "1.0.0"))
                    os.remove(path)
                    return

                # Stale
                if days_idle > self.stale_days:
                    if fp.get("status") != "stale":
                        logger.info(f"Skill '{name}' is stale ({days_idle} days idle). Marking.")
                        fp["status"] = "stale"
                        self._save_skill(path, fp, body)
                        await self._send_stale_notification(name, days_idle)
            
            # 4. Version Compression
            SkillManager.compress_versions(name, keep_recent=3)
                    
        except Exception as e:
            logger.error(f"Error checking skill {path}: {e}")

    async def _optimize_skill(self, path: str, fp: Dict[str, Any], body: str):
        name = fp.get("name")
        success_rate = fp.get("success_rate")
        avg_saved = fp.get("avg_iterations_saved")
        
        prompt = f"""你是一個技能優化專家。以下是一個自動提煉的技能文件，但其近期表現不佳（成功率 {success_rate}）。
請根據目前的技能內容，進行優化。

優化方向：
1. 精簡步驟，去除冗餘。
2. 補全可能遺漏的關鍵細節。
3. 調整 trigger_pattern，使其更精準。
4. 修正任何邏輯錯誤。

技能內容：
---
{yaml.dump(fp, allow_unicode=True)}
---
{body}

請輸出優化後的完整技能文件內容（YAML frontmatter + Markdown）："""

        try:
            response = await self.llm.ainvoke(prompt)
            new_content = response.content.strip()
            new_content = new_content.removeprefix("```yaml").removeprefix("```markdown").removeprefix("```")
            new_content = new_content.removesuffix("```").strip()
            
            # Archive old version before overwriting
            full_old_content = f"---\n{yaml.dump(fp, allow_unicode=True)}---\n{body}"
            SkillManager.archive_old_version(name, full_old_content, fp.get("version", "1.0.0"))
            
            # Update version and last_optimized
            new_m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)", new_content, re.DOTALL)
            if new_m:
                new_fp = yaml.safe_load(new_m.group(1)) or {}
                old_ver = fp.get("version", "1.0.0")
                parts = old_ver.split(".")
                new_ver = f"{parts[0]}.{int(parts[1]) + 1}.0" # Minor bump for optimization
                new_fp["version"] = new_ver
                new_fp["last_optimized"] = datetime.now().strftime("%Y-%m-%d")
                new_fp["usage_count"] = 0 # Reset stats for new version? Or keep them? 
                # Hermes resets them to track new version's performance.
                new_fp["success_rate"] = 1.0
                
                final_content = f"---\n{yaml.dump(new_fp, allow_unicode=True, sort_keys=False)}---\n{new_m.group(2)}"
                with open(path, "w", encoding="utf-8") as f:
                    f.write(final_content)
                logger.info(f"Skill '{name}' optimized to version {new_ver}")
        except Exception as e:
            logger.error(f"Failed to optimize skill {name}: {e}")

    def _save_skill(self, path: str, fp: Dict[str, Any], body: str):
        content = f"---\n{yaml.dump(fp, allow_unicode=True, sort_keys=False)}---\n{body}"
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)

    async def _send_stale_notification(self, skill_name: str, days_idle: int):
        try:
            bot = TelegramInterface()
            message = f"""⚠️ **[技能狀態變更]**

技能 `{skill_name}` 已標記為閒置 (stale)。
已 idle {days_idle} 天，建議檢視是否需要保留或歸檔。"""
            await bot.send_report_message(message)
        except Exception as e:
            logger.warning(f"Failed to send Telegram notification: {e}")
