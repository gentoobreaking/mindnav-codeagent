import os
import json
import re
import logging
from typing import List, Dict, Any, Optional
from langchain_core.messages import BaseMessage
from engine.llm_factory import LLMFactory
from engine.config_loader import ConfigLoader

logger = logging.getLogger(__name__)

AUTO_SKILL_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "engine", "skills", "auto"
)


class AutoSkillExtractor:
    def __init__(self):
        self.llm = LLMFactory.get_llm(role="pm", temperature=0)
        config = ConfigLoader.load_config().get("auto_skill_extraction", {})
        self.enabled = config.get("enabled", True)
        self.min_iterations = config.get("min_iterations_for_extraction", 3)
        self.max_skills_per_task = config.get("max_skills_per_task", 1)
        os.makedirs(AUTO_SKILL_DIR, exist_ok=True)

    def _already_extracted(self, source_task: str) -> bool:
        for fname in os.listdir(AUTO_SKILL_DIR):
            if not fname.endswith(".md"):
                continue
            path = os.path.join(AUTO_SKILL_DIR, fname)
            content = open(path, "r", encoding="utf-8").read()
            if f"source_task: {source_task}" in content:
                return True
        return False

    def _extract_trigger_pattern(self, messages: List[BaseMessage]) -> str:
        content = "\n".join([
            getattr(m, "content", "")[:500] for m in messages
            if hasattr(m, "content") and m.content
        ])
        prompt = f"""從以下對話中，提取 3-5 個「觸發此任務的關鍵詞」，用逗號分隔。
這些關鍵詞用於未來判斷是否該重複使用此任務的解法。

範例：Redis worker, 分散式架構, Coder Worker, 水平擴展

對話內容：
{content[-3000:]}

只輸出關鍵詞，不要其他文字："""
        try:
            response = self.llm.invoke(prompt)
            return response.content.strip().strip('"').strip("'")
        except Exception as e:
            logger.warning(f"Trigger pattern extraction failed: {e}")
            return ""

    async def extract(self, messages: List[BaseMessage],
                      outcome: Optional[Dict[str, Any]] = None,
                      thread_id: str = "unknown",
                      source_task: str = "",
                      source_role: str = "pm") -> Optional[str]:
        if not self.enabled:
            return None
        if not messages or len(messages) < 4:
            return None
        if source_task and self._already_extracted(source_task):
            logger.info(f"Skill already extracted for task {source_task}, skipping")
            return None

        outcome_status = (outcome or {}).get("status", "")
        if outcome_status and outcome_status != "success":
            logger.info(f"Outcome is {outcome_status}, skipping skill extraction")
            return None

        outcome_summary = (outcome or {}).get("summary", "")
        trigger_hint = self._extract_trigger_pattern(messages)
        content = "\n".join([
            f"{getattr(m, 'type', 'unknown')}: {(getattr(m, 'content', '') or '')[:2000]}"
            for m in messages if hasattr(m, "content") and m.content
        ])

        sharing_config = ConfigLoader.load_config().get("skill_sharing", {})
        policy = sharing_config.get("default_policy", "source_only")
        
        roles_instruction = f'["{source_role}"]'
        if policy == "auto_share":
            roles_instruction = '["*"]'
        elif policy == "manual":
            roles_instruction = f'["{source_role}"]'
        else:
            # For "source_only" or default, LLM can still suggest if it's very general
            roles_instruction = f'["{source_role}"] (若此技能極度通用，可改為 ["*"] 或加入其他角色)'

        prompt = f"""你是一個技能提煉專家。根據以下對話內容，提煉出一個可重用的技能文件。

技能文件格式（嚴格 YAML frontmatter + Markdown 正文）：

---
name: <kebab-case 技能名稱，簡短>
trigger_pattern: {trigger_hint or '<根據內容填寫觸發關鍵詞，逗號分隔>'}
type: auto_extracted
source_task: {source_task or 'unknown'}
source_role: {source_role}
applicable_roles: {roles_instruction}
created: {__import__('datetime').datetime.now().strftime('%Y-%m-%d')}
usage_count: 0
success_rate: 1.0
version: 1.0.0
---

## 目標
一句話描述這個技能做什麼

## 步驟
1. 第一步
2. 第二步
...

## 關鍵決策
- 決策 1 與理由
- 決策 2 與理由

## 輸出格式
- 預期產出描述

## 注意事項
- 已知限制或前提條件

任務結果摘要：{outcome_summary}

對話內容：
{content[-5000:]}

請嚴格按照上述 YAML + Markdown 格式輸出，不要加入其他說明文字。"""

        try:
            response = await self.llm.ainvoke(prompt)
            skill_content = response.content.strip()
            skill_content = skill_content.removeprefix("```yaml").removeprefix("```markdown").removeprefix("```")
            skill_content = skill_content.removesuffix("```").strip()

            name_match = re.search(r'^name:\s*(\S+)', skill_content, re.MULTILINE)
            skill_name = name_match.group(1).strip() if name_match else f"skill_{source_task or thread_id[:8]}"

            skill_path = os.path.join(AUTO_SKILL_DIR, f"{skill_name}.md")
            
            # Version Management
            from engine.skills.manager import SkillManager
            if os.path.exists(skill_path):
                with open(skill_path, "r", encoding="utf-8") as f:
                    old_content = f.read()
                
                # Simple check for changes (ignoring whitespace)
                if skill_content.strip() != old_content.strip():
                    # Extract version
                    ver_match = re.search(r'^version:\s*(\d+\.\d+\.\d+)', old_content, re.MULTILINE)
                    old_ver = ver_match.group(1) if ver_match else "1.0.0"
                    
                    # Archive old version
                    SkillManager.archive_old_version(skill_name, old_content, old_ver)
                    
                    # Bump version (patch level)
                    parts = old_ver.split(".")
                    new_ver = f"{parts[0]}.{parts[1]}.{int(parts[2]) + 1}"
                    skill_content = re.sub(r'^version:\s*.*', f"version: {new_ver}", skill_content, flags=re.MULTILINE)
            
            with open(skill_path, "w", encoding="utf-8") as f:
                f.write(skill_content)
            logger.info(f"Auto skill extracted: {skill_name} ({skill_path})")
            return skill_name
        except Exception as e:
            logger.error(f"Skill extraction failed: {e}")
            return None
