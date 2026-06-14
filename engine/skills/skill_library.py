import os
import re
import logging
import yaml
from typing import List, Dict, Any, Optional
from engine.skills.manager import SkillManager, AutoMdSkill, AUTO_SKILL_DIR
from engine.config_loader import ConfigLoader

logger = logging.getLogger(__name__)


class SkillLibrary:
    """
    Unified interface for skill discovery, promotion, and sharing across agents.
    """
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(SkillLibrary, cls).__new__(cls)
        return cls._instance

    def list_skills(self, role: str = None, applicable: bool = True) -> List[AutoMdSkill]:
        """List skills, optionally filtered by role."""
        if applicable and role:
            return SkillManager.list_auto_skills(role=role)
        return SkillManager.list_auto_skills()

    def get_skill(self, name: str) -> Optional[AutoMdSkill]:
        """Get a single skill by name."""
        return SkillManager.get_auto_skill(name)

    def promote(self, skill_name: str, target_role: str):
        """
        Promote a skill to another role or to all roles ('*').
        """
        skill = self.get_skill(skill_name)
        if not skill:
            logger.error(f"Cannot promote unknown skill: {skill_name}")
            return False

        path = skill.path
        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()

            m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)", content, re.DOTALL)
            if not m:
                return False

            frontmatter_raw = m.group(1)
            body = m.group(2)
            fp = yaml.safe_load(frontmatter_raw) or {}

            roles = fp.get("applicable_roles", [])
            if target_role == "*":
                if "*" not in roles:
                    roles = ["*"]
            elif target_role not in roles:
                if "*" not in roles:
                    roles.append(target_role)
            
            fp["applicable_roles"] = roles
            
            new_frontmatter = yaml.dump(fp, allow_unicode=True, sort_keys=False)
            new_content = f"---\n{new_frontmatter}---\n{body}"
            
            with open(path, "w", encoding="utf-8") as f:
                f.write(new_content)
            
            # Refresh cache in SkillManager
            SkillManager._auto_skills.pop(skill_name, None)
            SkillManager._scan_auto_skills()
            
            logger.info(f"Skill '{skill_name}' promoted to role(s): {target_role}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to promote skill {skill_name}: {e}")
            return False

    def get_sharing_policy(self) -> str:
        config = ConfigLoader.load_config().get("skill_sharing", {})
        return config.get("default_policy", "source_only")
