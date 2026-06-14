import pytest
import os
import glob
from unittest.mock import patch, AsyncMock
from engine.skills.auto_skill_extractor import AutoSkillExtractor, AUTO_SKILL_DIR
from engine.skills.manager import SkillManager, AutoMdSkill
from langchain_core.messages import AIMessage, HumanMessage


@pytest.fixture(autouse=True)
def clean_auto_skills():
    yield
    for f in glob.glob(os.path.join(AUTO_SKILL_DIR, "*.md")):
        os.remove(f)
    SkillManager._auto_skills = {}


class TestAutoMdSkill:
    def test_parse_valid_skill(self):
        path = os.path.join(AUTO_SKILL_DIR, "test-skill.md")
        content = """---
name: test-skill
trigger_pattern: Redis, Worker
type: auto_extracted
source_task: T001
source_role: coder
applicable_roles: ["coder"]
created: 2026-05-18
usage_count: 0
success_rate: 1.0
version: 1.0.0
---

## 目標
測試技能

## 步驟
1. 第一步
"""
        os.makedirs(AUTO_SKILL_DIR, exist_ok=True)
        with open(path, "w") as f:
            f.write(content)

        skill = AutoMdSkill(path)
        assert skill.name == "test-skill"
        assert skill.frontmatter["trigger_pattern"] == "Redis, Worker"
        assert skill.frontmatter["source_role"] == "coder"
        assert "## 目標" in skill.body

    def test_matches_trigger(self):
        path = os.path.join(AUTO_SKILL_DIR, "redis-skill.md")
        content = """---
name: redis-skill
trigger_pattern: Redis, Worker, 分散式
applicable_roles: ["*"]
---
## 步驟"""
        with open(path, "w") as f:
            f.write(content)
        skill = AutoMdSkill(path)
        assert skill.matches_trigger("Redis worker setup")
        assert skill.matches_trigger("分散式架構設計")
        assert not skill.matches_trigger("前端頁面")

    def test_applicable_to(self):
        path = os.path.join(AUTO_SKILL_DIR, "role-skill.md")
        content = """---
name: role-skill
applicable_roles: ["coder", "architect"]
---
## 步驟"""
        with open(path, "w") as f:
            f.write(content)
        skill = AutoMdSkill(path)
        assert skill.is_applicable_to("coder") is True
        assert skill.is_applicable_to("architect") is True
        assert skill.is_applicable_to("security") is False

    def test_applicable_to_all(self):
        path = os.path.join(AUTO_SKILL_DIR, "global-skill.md")
        content = """---
name: global-skill
applicable_roles: ["*"]
---
## 步驟"""
        with open(path, "w") as f:
            f.write(content)
        skill = AutoMdSkill(path)
        assert skill.is_applicable_to("coder") is True
        assert skill.is_applicable_to("po") is True


class TestSkillManagerAutoSkills:
    def test_list_auto_skills(self):
        path = os.path.join(AUTO_SKILL_DIR, "skill-a.md")
        with open(path, "w") as f:
            f.write("---\nname: skill-a\napplicable_roles: [\"coder\"]\n---\nbody")
        path2 = os.path.join(AUTO_SKILL_DIR, "skill-b.md")
        with open(path2, "w") as f:
            f.write("---\nname: skill-b\napplicable_roles: [\"*\"]\n---\nbody")

        all_skills = SkillManager.list_auto_skills()
        assert len(all_skills) == 2

        coder_skills = SkillManager.list_auto_skills(role="coder")
        assert len(coder_skills) >= 1

    def test_get_auto_skill(self):
        path = os.path.join(AUTO_SKILL_DIR, "get-test.md")
        with open(path, "w") as f:
            f.write("---\nname: get-test\n---\n正文")
        skill = SkillManager.get_auto_skill("get-test")
        assert skill is not None
        assert skill.name == "get-test"
        assert SkillManager.get_auto_skill("nonexistent") is None


class TestAutoSkillExtractor:
    def test_disabled(self):
        with patch.object(AutoSkillExtractor, "__init__", lambda self: None):
            e = AutoSkillExtractor()
            e.enabled = False
            import asyncio
            result = asyncio.run(e.extract([]))
            assert result is None

    def test_already_extracted(self):
        path = os.path.join(AUTO_SKILL_DIR, "existing.md")
        with open(path, "w") as f:
            f.write("---\nsource_task: T999\n---\nbody")
        SkillManager._auto_skills = {}
        e = AutoSkillExtractor()
        assert e._already_extracted("T999") is True
        assert e._already_extracted("T000") is False

    def test_skip_non_success_outcome(self):
        import asyncio
        e = AutoSkillExtractor()
        result = asyncio.run(e.extract(
            [AIMessage(content="a")],
            outcome={"status": "failure"},
            source_task="T001"
        ))
        assert result is None

    def test_skip_few_messages(self):
        import asyncio
        e = AutoSkillExtractor()
        result = asyncio.run(e.extract(
            [AIMessage(content="a"), AIMessage(content="b"), AIMessage(content="c")],
        ))
        assert result is None

    def test_extract_trigger_pattern_empty_on_error(self):
        with patch("engine.skills.auto_skill_extractor.LLMFactory.get_llm") as mock_factory:
            mock_llm = type("MockLLM", (), {"invoke": lambda self, p: type("R", (), {"content": ""})()})()
            mock_factory.return_value = mock_llm
            e = AutoSkillExtractor()
            result = e._extract_trigger_pattern([AIMessage(content="")])
            assert result == ""
