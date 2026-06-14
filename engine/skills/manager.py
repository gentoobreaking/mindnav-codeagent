import importlib
import logging
import os
import re
import shutil
from typing import Dict, Any, Optional, List, Tuple
from engine.skills.base import BaseSkill
from engine.skills.clawhub_adapter import ClawhubAdapterSkill
from engine.skills.skills_guard import SkillsGuard
from engine.config_loader import ConfigLoader

logger = logging.getLogger(__name__)


class AutoMdSkill:
    """輕量容器，封裝 auto 目錄下的 .md 技能檔，支援版本管理與安全狀態"""
    def __init__(self, path: str):
        self.path = path
        self.name = os.path.splitext(os.path.basename(path))[0]
        self.frontmatter: Dict[str, Any] = {}
        self.body: str = ""
        self.security_status: str = "unknown"
        self.security_reasons: List[str] = []
        self._parse()

    def _parse(self):
        with open(self.path, "r", encoding="utf-8") as f:
            content = f.read()
        m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)", content, re.DOTALL)
        if m:
            try:
                import yaml
                self.frontmatter = yaml.safe_load(m.group(1)) or {}
            except Exception:
                self.frontmatter = {}
            self.body = m.group(2).strip()
        else:
            self.body = content.strip()
        
        # Default version if not present
        if "version" not in self.frontmatter:
            self.frontmatter["version"] = "1.0.0"

    def matches_trigger(self, query: str) -> bool:
        pattern = self.frontmatter.get("trigger_pattern", "")
        q = query.lower()
        return any(kw.strip().lower() in q for kw in pattern.split(",") if kw.strip())

    def is_applicable_to(self, role: str) -> bool:
        roles = self.frontmatter.get("applicable_roles", [])
        return "*" in roles or role in roles


AUTO_SKILL_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills", "auto"
)
AUTO_SKILL_ARCHIVE_DIR = os.path.join(AUTO_SKILL_DIR, "_archive")


class SkillManager:
    """負責動態載入與調度技能的管理器，支援安全掃描、信任分級與版本管理"""
    
    _skills: Dict[str, BaseSkill] = {}
    _auto_skills: Dict[str, AutoMdSkill] = {}
    CLAW_HUB_PATH = os.getenv("CLAW_HUB_PATH", "./clawhub")
    AUTO_SKILL_DIR = AUTO_SKILL_DIR
    AUTO_SKILL_ARCHIVE_DIR = AUTO_SKILL_ARCHIVE_DIR

    @classmethod
    def register_skill(cls, name: str, skill_instance: BaseSkill):
        cls._skills[name] = skill_instance
        logger.info(f"Skill '{name}' registered (trusted/manual).")

    @classmethod
    def list_auto_skills(cls, role: str = None) -> List[AutoMdSkill]:
        cls._scan_auto_skills()
        if role:
            return [s for s in cls._auto_skills.values() if s.is_applicable_to(role) and s.security_status != "block"]
        return [s for s in cls._auto_skills.values() if s.security_status != "block"]

    @classmethod
    def get_auto_skill(cls, name: str) -> Optional[AutoMdSkill]:
        cls._scan_auto_skills()
        skill = cls._auto_skills.get(name)
        if skill and skill.security_status == "block":
            config = ConfigLoader.load_config().get("skills_guard", {})
            action = config.get("action_on_block", "skip")
            msg = f"Blocked access to unsafe auto skill '{name}': {', '.join(skill.security_reasons)}"
            if action == "raise":
                raise RuntimeError(msg)
            else:
                logger.warning(msg)
                return None
        return skill

    @classmethod
    def _scan_auto_skills(cls):
        if not os.path.isdir(cls.AUTO_SKILL_DIR):
            return
        
        config = ConfigLoader.load_config().get("skills_guard", {})
        enabled = config.get("enabled", True)

        for fname in os.listdir(cls.AUTO_SKILL_DIR):
            if not fname.endswith(".md") or fname.startswith("_"):
                continue
            name = fname[:-3]
            path = os.path.join(cls.AUTO_SKILL_DIR, fname)
            
            # Check if already loaded or needs re-scan
            if name not in cls._auto_skills:
                skill = AutoMdSkill(path)
                
                if enabled:
                    status, reasons = SkillsGuard.scan_file(path)
                    skill.security_status = status
                    skill.security_reasons = reasons
                    if status == "block":
                        logger.error(f"Skill '{name}' BLOCKED by security guard: {', '.join(reasons)}")
                else:
                    skill.security_status = "pass"
                
                cls._auto_skills[name] = skill

    @classmethod
    def execute_skill(cls, name: str, params: Dict[str, Any]) -> str:
        if name not in cls._skills:
            if not cls._load_skill(name):
                return f"技能載入失敗: 無法找到技能 '{name}' 或安全檢查未通過"
        try:
            return cls._skills[name].execute(params)
        except Exception as e:
            logger.error(f"技能 '{name}' 執行錯誤: {e}")
            return f"技能執行異常: {str(e)}"

    @classmethod
    def _load_skill(cls, name: str) -> bool:
        # 1. engine.skills 內部標準技能 (Trusted)
        try:
            module_name = f"engine.skills.{name}"
            module = importlib.import_module(module_name)
            if name == "directory_standardization":
                class_name = "Directory_standardizationSkill"
            else:
                class_name = f"{name.split('_')[-1].capitalize()}Skill" if '_' in name else f"{name.capitalize()}Skill"
            cls._skills[name] = getattr(module, class_name)()
            return True
        except (ImportError, AttributeError):
            pass

        # 2. ClawHub 技能 (External - Requires scanning)
        try:
            skill_dir = os.path.join(cls.CLAW_HUB_PATH, name)
            skill_md_path = os.path.join(skill_dir, "skill.md")
            if os.path.exists(skill_md_path):
                config = ConfigLoader.load_config().get("skills_guard", {})
                if config.get("enabled", True):
                    status, reasons = SkillsGuard.scan_file(skill_md_path)
                    if status == "block":
                        logger.error(f"External skill '{name}' BLOCKED: {reasons}")
                        return False
                
                cls._skills[name] = ClawhubAdapterSkill(skill_dir)
                return True
        except Exception as e:
            logger.error(f"無法載入 ClawHub 技能 '{name}': {e}")

        return False

    @classmethod
    def archive_old_version(cls, name: str, content: str, old_version: str):
        """將舊版本技能存檔"""
        os.makedirs(cls.AUTO_SKILL_ARCHIVE_DIR, exist_ok=True)
        archive_path = os.path.join(cls.AUTO_SKILL_ARCHIVE_DIR, f"{name}_{old_version}.md")
        with open(archive_path, "w", encoding="utf-8") as f:
            f.write(content)
        logger.info(f"Archived old version of skill '{name}': {old_version}")

    @classmethod
    def compress_versions(cls, skill_name: str, keep_recent: int = 3):
        """壓縮舊版本，僅保留最近的 N 個版本"""
        if not os.path.exists(cls.AUTO_SKILL_ARCHIVE_DIR):
            return

        candidates = []
        for fname in os.listdir(cls.AUTO_SKILL_ARCHIVE_DIR):
            if fname.startswith(f"{skill_name}_") and fname.endswith(".md"):
                path = os.path.join(cls.AUTO_SKILL_ARCHIVE_DIR, fname)
                candidates.append((os.path.getmtime(path), path))

        # Sort by modification time (newest first)
        candidates.sort(key=lambda x: x[0], reverse=True)

        if len(candidates) > keep_recent:
            for _, path in candidates[keep_recent:]:
                try:
                    os.remove(path)
                    logger.info(f"Compressed (deleted) old skill version: {path}")
                except Exception as e:
                    logger.error(f"Failed to delete old version {path}: {e}")
