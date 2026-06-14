import pytest
import os
import yaml
from engine.skills.skill_library import SkillLibrary
from engine.skills.manager import SkillManager

def test_skill_library_role_filtering(tmp_path):
    # Setup temp auto dir
    test_auto_dir = tmp_path / "auto"
    test_auto_dir.mkdir()
    
    # 1. Coder skill
    coder_skill = test_auto_dir / "coder_skill.md"
    coder_skill.write_text("""---
name: coder_skill
source_role: coder
applicable_roles: ["coder"]
---
body""")

    # 2. Shared skill
    shared_skill = test_auto_dir / "shared_skill.md"
    shared_skill.write_text("""---
name: shared_skill
source_role: pm
applicable_roles: ["*"]
---
body""")
    
    # Patch SkillManager
    old_auto = SkillManager.AUTO_SKILL_DIR
    SkillManager.AUTO_SKILL_DIR = str(test_auto_dir)
    SkillManager.AUTO_SKILL_ARCHIVE_DIR = str(test_auto_dir / "_archive")
    SkillManager._auto_skills = {}
    
    library = SkillLibrary()
    
    try:
        # Coder should see both
        coder_skills = library.list_skills(role="coder")
        names = [s.name for s in coder_skills]
        assert "coder_skill" in names
        assert "shared_skill" in names
        
        # Architect should only see shared
        arch_skills = library.list_skills(role="architect")
        names_arch = [s.name for s in arch_skills]
        assert "coder_skill" not in names_arch
        assert "shared_skill" in names_arch
        
    finally:
        SkillManager.AUTO_SKILL_DIR = old_auto
        SkillManager._auto_skills = {}

def test_skill_promotion(tmp_path):
    test_auto_dir = tmp_path / "auto"
    test_auto_dir.mkdir()
    
    skill_path = test_auto_dir / "test_skill.md"
    skill_path.write_text("""---
name: test_skill
applicable_roles: ["coder"]
---
body""")
    
    old_auto = SkillManager.AUTO_SKILL_DIR
    SkillManager.AUTO_SKILL_DIR = str(test_auto_dir)
    SkillManager.AUTO_SKILL_ARCHIVE_DIR = str(test_auto_dir / "_archive")
    SkillManager._auto_skills = {}
    
    library = SkillLibrary()
    
    try:
        # Promote to architect
        library.promote("test_skill", "architect")
        
        # Check file content
        with open(skill_path, "r") as f:
            content = f.read()
        assert "architect" in content
        
        # Check listing
        arch_skills = library.list_skills(role="architect")
        assert "test_skill" in [s.name for s in arch_skills]
        
        # Promote to all
        library.promote("test_skill", "*")
        with open(skill_path, "r") as f:
            content = f.read()
        assert "*" in content
        
    finally:
        SkillManager.AUTO_SKILL_DIR = old_auto
        SkillManager._auto_skills = {}
