import pytest
import os
import yaml
import json
from datetime import datetime, timedelta
from engine.skills.skill_optimizer import SkillOptimizer
from engine.skills.manager import SkillManager

@pytest.mark.asyncio
async def test_skill_stale_and_archive(tmp_path):
    # Setup temp auto dir
    test_auto_dir = tmp_path / "auto"
    test_auto_dir.mkdir()
    
    # 1. Stale skill (35 days idle)
    stale_date = (datetime.now() - timedelta(days=35)).strftime("%Y-%m-%d")
    stale_path = test_auto_dir / "stale_skill.md"
    stale_path.write_text(f"""---
name: stale_skill
last_used: {stale_date}
status: active
version: 1.0.0
---
body""")

    # 2. Archive skill (95 days idle)
    arch_date = (datetime.now() - timedelta(days=95)).strftime("%Y-%m-%d")
    arch_path = test_auto_dir / "arch_skill.md"
    arch_path.write_text(f"""---
name: arch_skill
last_used: {arch_date}
status: active
version: 1.0.0
---
body""")

    import engine.skills.skill_optimizer
    old_auto = engine.skills.skill_optimizer.AUTO_SKILL_DIR
    engine.skills.skill_optimizer.AUTO_SKILL_DIR = str(test_auto_dir)
    
    # Mock SkillManager to use our temp archive
    old_mgr_auto = SkillManager.AUTO_SKILL_DIR
    old_mgr_arch = SkillManager.AUTO_SKILL_ARCHIVE_DIR
    SkillManager.AUTO_SKILL_DIR = str(test_auto_dir)
    SkillManager.AUTO_SKILL_ARCHIVE_DIR = str(test_auto_dir / "_archive")
    
    optimizer = SkillOptimizer()
    
    try:
        await optimizer.check_and_optimize_all()
        
        # Check stale_skill status
        with open(stale_path, "r") as f:
            content = f.read()
        assert "status: stale" in content
        
        # Check arch_skill is gone from auto and in archive
        assert not os.path.exists(arch_path)
        assert os.path.exists(test_auto_dir / "_archive" / "arch_skill_1.0.0.md")
        
    finally:
        engine.skills.skill_optimizer.AUTO_SKILL_DIR = old_auto
        SkillManager.AUTO_SKILL_DIR = old_mgr_auto
        SkillManager.AUTO_SKILL_ARCHIVE_DIR = old_mgr_arch

def test_version_compression(tmp_path):
    archive_dir = tmp_path / "_archive"
    archive_dir.mkdir()
    
    # Create 5 versions for skill_a
    for i in range(1, 6):
        v_path = archive_dir / f"skill_a_1.0.{i}.md"
        v_path.write_text(f"v1.0.{i}")
        # Set different mtimes
        os.utime(v_path, (1000, 1000 + i))
    
    SkillManager.AUTO_SKILL_ARCHIVE_DIR = str(archive_dir)
    
    # Compress, keep 3
    SkillManager.compress_versions("skill_a", keep_recent=3)
    
    # Check count
    remaining = [f for f in os.listdir(archive_dir) if f.startswith("skill_a")]
    assert len(remaining) == 3
    # Check if they are the newest (i=3, 4, 5)
    versions = sorted([f for f in remaining])
    assert "1.0.3" in versions[0]
    assert "1.0.4" in versions[1]
    assert "1.0.5" in versions[2]
