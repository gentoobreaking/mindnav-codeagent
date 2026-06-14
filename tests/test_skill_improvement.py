import pytest
import os
import yaml
import json
from engine.skills.skill_tracker import SkillTracker, STATS_FILE, AUTO_SKILL_DIR

def test_skill_tracker_basic(tmp_path):
    # Setup temp directories
    test_auto_dir = tmp_path / "auto"
    test_auto_dir.mkdir()
    
    test_stats_file = tmp_path / "skill_stats.json"
    
    # Create a dummy skill
    skill_path = test_auto_dir / "test_skill.md"
    content = """---
name: test_skill
usage_count: 0
success_rate: 1.0
version: 1.0.0
---
## Body
Step 1
"""
    skill_path.write_text(content)
    
    # Patch paths
    import engine.skills.skill_tracker
    old_stats = engine.skills.skill_tracker.STATS_FILE
    old_auto = engine.skills.skill_tracker.AUTO_SKILL_DIR
    engine.skills.skill_tracker.STATS_FILE = str(test_stats_file)
    engine.skills.skill_tracker.AUTO_SKILL_DIR = str(test_auto_dir)
    
    try:
        # 1. Track usage without skill (baseline)
        SkillTracker.track_usage([], "success", 10)
        with open(test_stats_file, "r") as f:
            stats = json.load(f)
        assert stats["total_no_skill_sessions"] == 1
        assert stats["global_avg_iterations_no_skill"] == 10.0
        
        # 2. Track usage with skill (success)
        # Baseline is 10, iterations is 6 -> saved 4
        SkillTracker.track_usage(["test_skill"], "success", 6)
        
        with open(skill_path, "r") as f:
            new_content = f.read()
        
        m = os.path.split(skill_path)[1]
        # Parse YAML from new_content
        import re
        match = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)", new_content, re.DOTALL)
        fp = yaml.safe_load(match.group(1))
        
        assert fp["usage_count"] == 1
        assert fp["success_rate"] == 1.0
        assert fp["avg_iterations_saved"] == 4.0
        assert "last_used" in fp
        
        # 3. Track usage with skill (failure)
        # Baseline 10, iterations 10 -> saved 0
        SkillTracker.track_usage(["test_skill"], "failure", 10)
        
        with open(skill_path, "r") as f:
            new_content2 = f.read()
        match2 = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)", new_content2, re.DOTALL)
        fp2 = yaml.safe_load(match2.group(1))
        
        assert fp2["usage_count"] == 2
        assert fp2["success_rate"] == 0.5
        assert fp2["avg_iterations_saved"] == 2.0 # (4 + 0) / 2
        
    finally:
        engine.skills.skill_tracker.STATS_FILE = old_stats
        engine.skills.skill_tracker.AUTO_SKILL_DIR = old_auto

@pytest.mark.asyncio
async def test_skill_optimizer_triggers(tmp_path):
    from engine.skills.skill_optimizer import SkillOptimizer
    
    test_auto_dir = tmp_path / "auto"
    test_auto_dir.mkdir()
    
    # 1. Test Optimization Trigger (usage >= 5, success < 0.7)
    opt_skill_path = test_auto_dir / "opt_skill.md"
    opt_skill_path.write_text("""---
name: opt_skill
usage_count: 6
success_rate: 0.5
version: 1.0.0
---
body""")
    
    # 2. Test Promotion Trigger (usage >= 10, success > 0.95)
    promo_skill_path = test_auto_dir / "promo_skill.md"
    promo_skill_path.write_text("""---
name: promo_skill
usage_count: 12
success_rate: 0.98
type: auto_extracted
version: 1.0.0
---
body""")
    
    # 3. Test Deprecation Trigger (idle > 90 days)
    import datetime
    dep_date = (datetime.datetime.now() - datetime.timedelta(days=100)).strftime("%Y-%m-%d")
    dep_skill_path = test_auto_dir / "dep_skill.md"
    dep_skill_path.write_text(f"""---
name: dep_skill
last_used: {dep_date}
version: 1.0.0
---
body""")

    # Patch AUTO_SKILL_DIR in optimizer
    import engine.skills.skill_optimizer
    old_auto = engine.skills.skill_optimizer.AUTO_SKILL_DIR
    engine.skills.skill_optimizer.AUTO_SKILL_DIR = str(test_auto_dir)
    
    from unittest.mock import MagicMock, AsyncMock, patch
    
    optimizer = SkillOptimizer()
    optimizer._optimize_skill = AsyncMock()
    
    try:
        await optimizer.check_and_optimize_all()
        
        # Check optimization was called for opt_skill
        optimizer._optimize_skill.assert_called_once()
        
        # Check promotion happened for promo_skill
        with open(promo_skill_path, "r") as f:
            promo_content = f.read()
        assert "type: trusted" in promo_content
        
        # Check deprecation happened for dep_skill
        assert not os.path.exists(dep_skill_path)
        
    finally:
        engine.skills.skill_optimizer.AUTO_SKILL_DIR = old_auto
