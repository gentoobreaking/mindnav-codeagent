import pytest
import os
import glob
from unittest.mock import patch
from engine.skills.skill_matcher import SkillMatcher
from engine.skills.manager import SkillManager, AUTO_SKILL_DIR


@pytest.fixture(autouse=True)
def setup_skills():
    os.makedirs(AUTO_SKILL_DIR, exist_ok=True)
    skills = {
        "redis-worker.md": """---
name: redis-worker
trigger_pattern: Redis, Worker, 分散式, Coder Worker
applicable_roles: ["coder", "devops"]
---
## 步驟
1. 設定 Redis 連線
2. 啟動 Worker
""",
        "git-rollback.md": """---
name: git-rollback
trigger_pattern: Git, rollback, 回滾, 審計
applicable_roles: ["*"]
---
## 步驟
1. 檢查 git status
2. 執行 rollback
""",
        "css-style.md": """---
name: css-style
trigger_pattern: CSS, 前端, 樣式, Tailwind
applicable_roles: ["coder"]
---
## 步驟
1. 調整 CSS
""",
    }
    for fname, content in skills.items():
        with open(os.path.join(AUTO_SKILL_DIR, fname), "w") as f:
            f.write(content)
    SkillManager._auto_skills = {}
    SkillManager._scan_auto_skills()
    yield
    for f in glob.glob(os.path.join(AUTO_SKILL_DIR, "*.md")):
        os.remove(f)
    SkillManager._auto_skills = {}


class TestSkillMatcher:
    def test_keyword_match_by_role(self):
        matcher = SkillMatcher(role="coder")
        results = matcher.match("設定 Redis Worker 分散式架構")
        assert len(results) >= 1
        names = [r["name"] for r in results]
        assert "redis-worker" in names

    def test_keyword_match_excludes_other_role(self):
        matcher = SkillMatcher(role="po")
        results = matcher.match("Redis Worker")
        for r in results:
            roles = r["frontmatter"].get("applicable_roles", [])
            assert "po" in roles or "*" in roles

    def test_keyword_match_no_results(self):
        matcher = SkillMatcher(role="coder")
        results = matcher.match("量子計算 蛋白質摺疊")
        assert len(results) == 0

    def test_disabled(self):
        with patch.object(SkillMatcher, "__init__", lambda self, role: None):
            m = SkillMatcher(role="coder")
            m.enabled = False
            m.top_k = 3
            m.role = "coder"
            assert m.match("anything") == []

    def test_empty_query(self):
        matcher = SkillMatcher(role="coder")
        assert matcher.match("") == []

    def test_format_context(self):
        matcher = SkillMatcher(role="coder")
        results = matcher.match("Git rollback")
        context = matcher.format_context(results)
        if results:
            assert "<skill-context>" in context
            assert "</skill-context>" in context
            assert "git-rollback" in context

    def test_empty_format_context(self):
        matcher = SkillMatcher(role="coder")
        assert matcher.format_context([]) == ""

    def test_keyword_match_ranking(self):
        matcher = SkillMatcher(role="coder")
        results = matcher.match("Git rollback 審計")
        if len(results) >= 2:
            assert results[0]["score"] >= results[1]["score"]

    def test_all_roles_match(self):
        matcher = SkillMatcher(role="security")
        results = matcher.match("Git rollback")
        assert len(results) >= 1