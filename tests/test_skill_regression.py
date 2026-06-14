import pytest
import os
import yaml
import shutil
from engine.skills.skill_tracker import SkillTracker
from engine.skills.skill_rollback import SkillRollback
from engine.skills.manager import SkillManager

def test_degradation_detection(tmp_path):
    test_auto_dir = tmp_path / "auto"
    test_auto_dir.mkdir()
    
    skill_path = test_auto_dir / "test_skill.md"
    # Initial skill: 5 usages, 100% SR
    skill_path.write_text("""---
name: test_skill
usage_count: 5
success_rate: 1.0
recent_outcomes: [1, 1, 1, 1, 1]
recent_success_rate: 1.0
version: 1.0.0
---
body""")

    import engine.skills.skill_tracker
    import engine.skills.skill_rollback
    
    old_auto = engine.skills.skill_tracker.AUTO_SKILL_DIR
    old_quarantine = engine.skills.skill_tracker.AUTO_SKILL_QUARANTINE_DIR
    
    engine.skills.skill_tracker.AUTO_SKILL_DIR = str(test_auto_dir)
    engine.skills.skill_tracker.AUTO_SKILL_QUARANTINE_DIR = str(test_auto_dir / "_quarantine")
    engine.skills.skill_rollback.AUTO_SKILL_DIR = str(test_auto_dir)
    engine.skills.skill_rollback.AUTO_SKILL_QUARANTINE_DIR = str(test_auto_dir / "_quarantine")
    
    SkillManager.AUTO_SKILL_DIR = str(test_auto_dir)
    SkillManager._auto_skills = {}

    try:
        # Trigger degradation: 1 success, 4 failures -> Recent SR = 0.2
        # After 3 failures it will be quarantined
        for _ in range(4):
            SkillTracker.track_usage(["test_skill"], "failure", 10)
        
        # Check if quarantined
        quarantine_dir = test_auto_dir / "_quarantine"
        quarantine_path = quarantine_dir / "test_skill.md"
        assert os.path.exists(quarantine_path)
        
        with open(quarantine_path, "r") as f:
            content = f.read()
        
        assert "status: quarantined" in content
        assert "degradation_log" in content
        
    finally:
        engine.skills.skill_tracker.AUTO_SKILL_DIR = old_auto
        engine.skills.skill_tracker.AUTO_SKILL_QUARANTINE_DIR = old_quarantine
        SkillManager.AUTO_SKILL_DIR = old_auto

def test_quarantine_on_consecutive_failures(tmp_path):
    test_auto_dir = tmp_path / "auto"
    test_auto_dir.mkdir()
    quarantine_dir = test_auto_dir / "_quarantine"
    
    skill_path = test_auto_dir / "bad_skill.md"
    skill_path.write_text("""---
name: bad_skill
usage_count: 2
success_rate: 1.0
recent_outcomes: [1, 1]
version: 1.0.0
---
body""")

    import engine.skills.skill_tracker
    old_auto = engine.skills.skill_tracker.AUTO_SKILL_DIR
    old_quarantine = engine.skills.skill_tracker.AUTO_SKILL_QUARANTINE_DIR
    
    engine.skills.skill_tracker.AUTO_SKILL_DIR = str(test_auto_dir)
    engine.skills.skill_tracker.AUTO_SKILL_QUARANTINE_DIR = str(quarantine_dir)
    
    SkillManager.AUTO_SKILL_DIR = str(test_auto_dir)
    SkillManager._auto_skills = {}

    try:
        # 3 consecutive failures (threshold is 3 in config)
        for _ in range(3):
            SkillTracker.track_usage(["bad_skill"], "failure", 5)
            
        assert not os.path.exists(skill_path)
        assert os.path.exists(quarantine_dir / "bad_skill.md")
        
        with open(quarantine_dir / "bad_skill.md", "r") as f:
            content = f.read()
        assert "status: quarantined" in content
        
        # Skill should not be in list_auto_skills
        assert "bad_skill" not in [s.name for s in SkillManager.list_auto_skills()]
        
    finally:
        engine.skills.skill_tracker.AUTO_SKILL_DIR = old_auto
        engine.skills.skill_tracker.AUTO_SKILL_QUARANTINE_DIR = old_quarantine

def test_rollback(tmp_path):
    test_auto_dir = tmp_path / "auto"
    test_auto_dir.mkdir()
    archive_dir = test_auto_dir / "_archive"
    archive_dir.mkdir()
    
    # Current (broken) version
    skill_path = test_auto_dir / "fixme.md"
    skill_path.write_text("""---
name: fixme
version: 1.1.0
status: degrading
---
broken body""")

    # Archived (good) version
    arch_path = archive_dir / "fixme_1.0.0.md"
    arch_path.write_text("""---
name: fixme
version: 1.0.0
status: active
---
good body""")

    import engine.skills.skill_rollback
    import engine.skills.manager
    
    old_auto = engine.skills.manager.AUTO_SKILL_DIR
    old_archive = engine.skills.manager.AUTO_SKILL_ARCHIVE_DIR
    
    engine.skills.manager.AUTO_SKILL_DIR = str(test_auto_dir)
    engine.skills.manager.AUTO_SKILL_ARCHIVE_DIR = str(archive_dir)
    engine.skills.skill_rollback.AUTO_SKILL_DIR = str(test_auto_dir)
    engine.skills.skill_rollback.AUTO_SKILL_ARCHIVE_DIR = str(archive_dir)
    engine.skills.skill_rollback.AUTO_SKILL_QUARANTINE_DIR = str(test_auto_dir / "_quarantine")
    
    SkillManager._auto_skills = {}

    try:
        assert SkillRollback.rollback("fixme")
        
        with open(skill_path, "r") as f:
            content = f.read()
            
        assert "version: 1.0.0" in content
        assert "good body" in content
        assert "status: active" in content
        assert "rollback_log" in content
        
    finally:
        engine.skills.manager.AUTO_SKILL_DIR = old_auto
        engine.skills.manager.AUTO_SKILL_ARCHIVE_DIR = old_archive
