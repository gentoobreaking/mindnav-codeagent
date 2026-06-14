import os
import re
import json
import logging
import yaml
from datetime import datetime
from typing import List, Dict, Any, Optional, Literal
from engine.config_loader import ConfigLoader

logger = logging.getLogger(__name__)

STATS_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "data", "skill_stats.json"
)

FEEDBACK_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "data", "feedback"
)

AUTO_SKILL_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills", "auto"
)
AUTO_SKILL_QUARANTINE_DIR = os.path.join(AUTO_SKILL_DIR, "_quarantine")


class UserFeedback:
    def __init__(self, thread_id: str, action: Literal["approve", "reject", "revise"], task_id: str = "", comment: Optional[str] = None, related_skills: List[str] = None):
        self.thread_id = thread_id
        self.task_id = task_id
        self.action = action
        self.comment = comment
        self.timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.related_skills = related_skills or []

    def to_dict(self):
        return {
            "thread_id": self.thread_id,
            "task_id": self.task_id,
            "action": self.action,
            "comment": self.comment,
            "timestamp": self.timestamp,
            "related_skills": self.related_skills
        }


class SkillTracker:
    @staticmethod
    def record_feedback(feedback: UserFeedback):
        """Record human feedback and update related skills."""
        # 1. Persist feedback
        os.makedirs(FEEDBACK_DIR, exist_ok=True)
        today = datetime.now().strftime("%Y-%m-%d")
        feedback_file = os.path.join(FEEDBACK_DIR, f"{today}.jsonl")
        
        try:
            with open(feedback_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(feedback.to_dict(), ensure_ascii=False) + "\n")
        except Exception as e:
            logger.error(f"Failed to persist feedback: {e}")

        if not feedback.related_skills:
            return

        # 2. Update skills based on feedback
        config = ConfigLoader.load_config().get("user_feedback", {})
        reject_weight = config.get("reject_weights", 2.0)
        
        for skill_name in feedback.related_skills:
            SkillTracker._apply_feedback_to_skill(skill_name, feedback, reject_weight)

    @staticmethod
    def _apply_feedback_to_skill(name: str, feedback: UserFeedback, reject_weight: float):
        path = os.path.join(AUTO_SKILL_DIR, f"{name}.md")
        if not os.path.exists(path):
            return

        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()

            m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)", content, re.DOTALL)
            if not m: return

            fp = yaml.safe_load(m.group(1)) or {}
            body = m.group(2)

            usage_count = fp.get("usage_count", 0)
            success_rate = fp.get("success_rate", 1.0)
            
            # Weighted update
            if feedback.action == "approve":
                # Regular success
                new_success_rate = (success_rate * usage_count + 1.0) / (usage_count + 1)
                usage_inc = 1
            elif feedback.action == "reject":
                # Failure with higher weight
                new_success_rate = (success_rate * usage_count + 0.0 * reject_weight) / (usage_count + reject_weight)
                usage_inc = reject_weight
                # Log feedback comment if present
                if feedback.comment:
                    log = fp.get("feedback_log", [])
                    log.append(f"{feedback.timestamp}: REJECT - {feedback.comment}")
                    fp["feedback_log"] = log
            elif feedback.action == "revise":
                # Partial failure
                new_success_rate = (success_rate * usage_count + 0.5) / (usage_count + 1)
                usage_inc = 1
            else:
                return

            fp["usage_count"] = usage_count + usage_inc
            fp["success_rate"] = round(new_success_rate, 3)
            
            # Also update recent outcomes
            recent = fp.get("recent_outcomes", [])
            recent.append(1 if feedback.action == "approve" else 0)
            fp["recent_outcomes"] = recent[-10:]
            
            # Check for degradation after human feedback
            SkillTracker._check_degradation(name, fp, path, body)

            new_frontmatter = yaml.dump(fp, allow_unicode=True, sort_keys=False)
            if os.path.exists(path):
                with open(path, "w", encoding="utf-8") as f:
                    f.write(f"---\n{new_frontmatter}---\n{body}")
            
            logger.info(f"Applied human feedback '{feedback.action}' to skill '{name}'")

        except Exception as e:
            logger.error(f"Error applying feedback to skill {name}: {e}")

    @staticmethod
    def _load_stats() -> Dict[str, Any]:
        if os.path.exists(STATS_FILE):
            try:
                with open(STATS_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {"global_avg_iterations_no_skill": 5.0, "total_no_skill_sessions": 0}

    @staticmethod
    def _save_stats(stats: Dict[str, Any]):
        os.makedirs(os.path.dirname(STATS_FILE), exist_ok=True)
        with open(STATS_FILE, "w", encoding="utf-8") as f:
            json.dump(stats, f, indent=2)

    @classmethod
    def track_usage(cls, skill_names: List[str], outcome: str, iterations: int):
        """
        Track usage of one or more skills.
        
        Args:
            skill_names: List of skill names used in the session.
            outcome: 'success' or 'failure'.
            iterations: Total iterations in the session.
        """
        stats = cls._load_stats()
        
        if not skill_names:
            # Update global baseline for non-skill sessions
            current_avg = stats.get("global_avg_iterations_no_skill", 5.0)
            count = stats.get("total_no_skill_sessions", 0)
            new_avg = (current_avg * count + iterations) / (count + 1)
            stats["global_avg_iterations_no_skill"] = round(new_avg, 2)
            stats["total_no_skill_sessions"] = count + 1
            cls._save_stats(stats)
            return

        baseline = stats.get("global_avg_iterations_no_skill", 5.0)
        iterations_saved = baseline - iterations

        for name in skill_names:
            cls._update_skill_file(name, outcome == "success", iterations_saved)

    @classmethod
    def _update_skill_file(cls, name: str, is_success: bool, iterations_saved: float):
        path = os.path.join(AUTO_SKILL_DIR, f"{name}.md")
        if not os.path.exists(path):
            logger.debug(f"Skill file not found for tracking: {path}")
            return

        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()

            m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)", content, re.DOTALL)
            if not m:
                return

            frontmatter_raw = m.group(1)
            body = m.group(2)
            
            try:
                fp = yaml.safe_load(frontmatter_raw) or {}
            except Exception:
                return

            # Update fields
            usage_count = fp.get("usage_count", 0)
            success_rate = fp.get("success_rate", 1.0)
            avg_saved = fp.get("avg_iterations_saved", 0.0)
            
            # Regression metrics (T062)
            recent_outcomes = fp.get("recent_outcomes", [])
            recent_outcomes.append(1 if is_success else 0)
            # Window size N=10
            recent_outcomes = recent_outcomes[-10:]
            fp["recent_outcomes"] = recent_outcomes
            
            recent_success_rate = sum(recent_outcomes) / len(recent_outcomes) if recent_outcomes else 1.0
            fp["recent_success_rate"] = round(recent_success_rate, 3)

            # Recalculate success rate
            new_success_rate = (success_rate * usage_count + (1.0 if is_success else 0.0)) / (usage_count + 1)
            # Recalculate avg iterations saved
            new_avg_saved = (avg_saved * usage_count + iterations_saved) / (usage_count + 1)
            
            fp["usage_count"] = usage_count + 1
            fp["success_rate"] = round(new_success_rate, 3)
            fp["avg_iterations_saved"] = round(new_avg_saved, 2)
            fp["last_used"] = datetime.now().strftime("%Y-%m-%d")
            
            # Regression detection logic
            cls._check_degradation(name, fp, path, body)

            new_frontmatter = yaml.dump(fp, allow_unicode=True, sort_keys=False)
            new_content = f"---\n{new_frontmatter}---\n{body}"
            
            # Only write if file still exists (not quarantined)
            if os.path.exists(path):
                with open(path, "w", encoding="utf-8") as f:
                    f.write(new_content)
                
            logger.info(f"Tracked usage for skill '{name}': success={is_success}, saved={iterations_saved}")
            
        except Exception as e:
            logger.error(f"Failed to update skill file {path}: {e}")

    @classmethod
    def _check_degradation(cls, name: str, fp: Dict[str, Any], path: str, body: str):
        config = ConfigLoader.load_config().get("skill_regression", {})
        enabled = config.get("enabled", True)
        if not enabled:
            return

        recent_success_rate = fp.get("recent_success_rate", 1.0)
        overall_success_rate = fp.get("success_rate", 1.0)
        avg_saved = fp.get("avg_iterations_saved", 0.0)
        recent_outcomes = fp.get("recent_outcomes", [])
        usage_count = fp.get("usage_count", 0)

        degradation_log = fp.get("degradation_log", [])
        status = fp.get("status", "active")

        # Thresholds
        sr_threshold = config.get("sr_threshold", 0.7)
        consecutive_failures_threshold = config.get("consecutive_failures", 3)

        is_degrading = False
        reasons = []

        # 1. Recent success rate significantly lower than overall
        if usage_count >= 5 and recent_success_rate < overall_success_rate * sr_threshold:
            is_degrading = True
            reasons.append(f"Recent SR ({recent_success_rate}) < Overall SR ({overall_success_rate}) * {sr_threshold}")

        # 2. Iterations saved trend (negative savings)
        if usage_count >= 3 and avg_saved < 0:
            is_degrading = True
            reasons.append(f"Average iterations saved is negative: {avg_saved}")

        # 3. Consecutive failures
        if len(recent_outcomes) >= consecutive_failures_threshold and all(o == 0 for o in recent_outcomes[-consecutive_failures_threshold:]):
            is_critical = True
            reasons.append(f"Consecutive failures reached threshold: {consecutive_failures_threshold}")
        else:
            is_critical = False

        if is_critical:
            logger.error(f"Skill '{name}' CRITICAL degradation detected: {', '.join(reasons)}")
            fp["status"] = "quarantined"
            fp["degradation_reasons"] = reasons
            degradation_log.append(f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}: CRITICAL - {'; '.join(reasons)}")
            fp["degradation_log"] = degradation_log
            
            # Quarantine the file
            cls._quarantine_skill(name, fp, path, body)
        elif is_degrading:
            logger.warning(f"Skill '{name}' DEGRADING detected: {', '.join(reasons)}")
            fp["status"] = "degrading"
            degradation_log.append(f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}: DEGRADING - {'; '.join(reasons)}")
            fp["degradation_log"] = degradation_log

    @classmethod
    def _quarantine_skill(cls, name: str, fp: Dict[str, Any], path: str, body: str):
        os.makedirs(AUTO_SKILL_QUARANTINE_DIR, exist_ok=True)
        quarantine_path = os.path.join(AUTO_SKILL_QUARANTINE_DIR, f"{name}.md")
        
        new_frontmatter = yaml.dump(fp, allow_unicode=True, sort_keys=False)
        content = f"---\n{new_frontmatter}---\n{body}"
        
        with open(quarantine_path, "w", encoding="utf-8") as f:
            f.write(content)
        
        if os.path.exists(path):
            os.remove(path)
        
        # Invalidate cache
        from engine.skills.manager import SkillManager
        SkillManager._auto_skills.pop(name, None)
        logger.info(f"Skill '{name}' quarantined to {quarantine_path}")

    @classmethod
    def degradation_report(cls) -> List[Dict[str, Any]]:
        """List all degrading or quarantined skills."""
        report = []
        for directory in (AUTO_SKILL_DIR, AUTO_SKILL_QUARANTINE_DIR):
            if not os.path.isdir(directory):
                continue
            for fname in os.listdir(directory):
                if not fname.endswith(".md") or fname.startswith("_"):
                    continue
                path = os.path.join(directory, fname)
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        content = f.read()
                    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)", content, re.DOTALL)
                    if not m:
                        continue
                    fp = yaml.safe_load(m.group(1)) or {}
                    status = fp.get("status", "active")
                    recent_sr = fp.get("recent_success_rate")
                    overall_sr = fp.get("success_rate", 1.0)
                    if status in ("degrading", "quarantined") or (recent_sr is not None and recent_sr < overall_sr * 0.7):
                        report.append({
                            "name": fp.get("name", os.path.splitext(fname)[0]),
                            "status": status,
                            "usage_count": fp.get("usage_count", 0),
                            "success_rate": overall_sr,
                            "recent_success_rate": recent_sr,
                            "avg_iterations_saved": fp.get("avg_iterations_saved", 0),
                            "degradation_reasons": fp.get("degradation_reasons", []),
                            "degradation_log": fp.get("degradation_log", []),
                        })
                except Exception as e:
                    logger.warning(f"Failed to read skill {fname}: {e}")
        return report
