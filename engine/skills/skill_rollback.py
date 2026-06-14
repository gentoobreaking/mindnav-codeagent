import os
import re
import logging
import yaml
from typing import Optional
from engine.skills.manager import SkillManager, AUTO_SKILL_DIR, AUTO_SKILL_ARCHIVE_DIR
from engine.skills.skill_tracker import AUTO_SKILL_QUARANTINE_DIR

logger = logging.getLogger(__name__)


class SkillRollback:
    @staticmethod
    def rollback(skill_name: str, target_version: Optional[str] = None) -> bool:
        """
        Rollback a skill to a previous version from archive.
        
        Args:
            skill_name: Name of the skill.
            target_version: Optional specific version to rollback to. 
                           If None, rolls back to the latest archived version.
        """
        if not os.path.exists(AUTO_SKILL_ARCHIVE_DIR):
            logger.error("Archive directory not found.")
            return False

        # Find candidate files in archive
        candidates = []
        for fname in os.listdir(AUTO_SKILL_ARCHIVE_DIR):
            if fname.startswith(f"{skill_name}_") and fname.endswith(".md"):
                # Extract version from filename: {name}_{version}.md
                version = fname[len(skill_name)+1:-3]
                candidates.append((version, os.path.join(AUTO_SKILL_ARCHIVE_DIR, fname)))

        if not candidates:
            logger.error(f"No archived versions found for skill '{skill_name}'")
            return False

        # Sort by version (semver-ish)
        def semver_key(v):
            return [int(x) for x in re.findall(r'\d+', v)]
        
        candidates.sort(key=lambda x: semver_key(x[0]), reverse=True)

        selected_file = None
        if target_version:
            for v, path in candidates:
                if v == target_version:
                    selected_file = path
                    break
            if not selected_file:
                logger.error(f"Version {target_version} not found for skill '{skill_name}'")
                return False
        else:
            selected_file = candidates[0][1]

        try:
            with open(selected_file, "r", encoding="utf-8") as f:
                content = f.read()

            # Prepare restored content
            m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)", content, re.DOTALL)
            if not m:
                return False

            fp = yaml.safe_load(m.group(1)) or {}
            body = m.group(2)

            # Add rollback metadata
            fp["status"] = "active"
            rollback_log = fp.get("rollback_log", [])
            from datetime import datetime
            rollback_log.append(f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}: Rolled back to version {fp.get('version')}")
            fp["rollback_log"] = rollback_log
            
            # Reset degradation metrics
            fp.pop("recent_outcomes", None)
            fp.pop("recent_success_rate", None)
            fp.pop("degradation_reasons", None)

            new_frontmatter = yaml.dump(fp, allow_unicode=True, sort_keys=False)
            final_content = f"---\n{new_frontmatter}---\n{body}"

            # Path to restore to
            active_path = os.path.join(AUTO_SKILL_DIR, f"{skill_name}.md")
            quarantine_path = os.path.join(AUTO_SKILL_QUARANTINE_DIR, f"{skill_name}.md")

            # Remove from quarantine if exists
            if os.path.exists(quarantine_path):
                os.remove(quarantine_path)

            with open(active_path, "w", encoding="utf-8") as f:
                f.write(final_content)

            # Refresh SkillManager cache
            SkillManager._auto_skills.pop(skill_name, None)
            SkillManager._scan_auto_skills()

            logger.info(f"Skill '{skill_name}' successfully rolled back to version {fp.get('version')}")
            return True

        except Exception as e:
            logger.error(f"Failed to rollback skill {skill_name}: {e}")
            return False
