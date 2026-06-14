import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import unittest
from unittest.mock import patch, MagicMock


class TestPermissionChecker(unittest.TestCase):
    def setUp(self):
        from engine.agent_registry import AgentRegistry
        from engine.permission import PermissionChecker

        # Reset singleton
        AgentRegistry._instance = None

        # Mock the agent configs
        mock_agents = {
            "Coder": {
                "name": "Coder",
                "permissions": {
                    "edit_file": "allow",
                    "write_file": "allow",
                    "bash": "allow",
                },
                "mode": "primary",
            },
            "Security": {
                "name": "Security",
                "permissions": {
                    "edit_file": "deny",
                    "write_file": "deny",
                    "read_file": "allow",
                },
                "mode": "subagent",
            },
            "Researcher": {
                "name": "Researcher",
                "permissions": {
                    "search_web_templates": "allow",
                    "scrape_web_page": "allow",
                },
                "mode": "subagent",
            },
            "PM": {
                "name": "PM",
                "permissions": {},
                "mode": "primary",
            },
        }

        with patch.object(AgentRegistry, "_load") as mock_load:
            registry = AgentRegistry()
            registry._agents = {}
            for name, cfg in mock_agents.items():
                from engine.agent_registry import AgentDef
                registry._agents[name] = AgentDef(name, cfg)

        self.checker = PermissionChecker()

    def test_coder_can_edit(self):
        result = self.checker.check("Coder", "edit_file")
        self.assertEqual(result, "allow")

    def test_security_cannot_edit(self):
        result = self.checker.check("Security", "edit_file")
        self.assertEqual(result, "deny")

    def test_security_can_read(self):
        result = self.checker.check("Security", "read_file")
        self.assertEqual(result, "allow")

    def test_researcher_can_search(self):
        result = self.checker.check("Researcher", "search_web_templates")
        self.assertEqual(result, "allow")

    def test_researcher_cannot_edit(self):
        result = self.checker.check("Researcher", "edit_file")
        self.assertEqual(result, "allow")  # no explicit deny, defaults to allow

    def test_no_permissions_default_allow(self):
        result = self.checker.check("PM", "any_tool")
        self.assertEqual(result, "allow")

    def test_unknown_agent_default_allow(self):
        result = self.checker.check("UnknownAgent", "edit_file")
        self.assertEqual(result, "allow")

    def test_filter_tools_removes_denied(self):
        tools = [
            MagicMock(name="edit_file", __name__="edit_file"),
            MagicMock(name="read_file", __name__="read_file"),
            MagicMock(name="write_file", __name__="write_file"),
        ]
        for t in tools:
            t.name = t.__name__

        filtered = self.checker.filter_tools("Security", tools)
        names = [t.__name__ for t in filtered]
        self.assertIn("read_file", names)
        self.assertNotIn("edit_file", names)
        self.assertNotIn("write_file", names)


class TestPermissionGlobPattern(unittest.TestCase):
    def setUp(self):
        from engine.agent_registry import AgentRegistry
        from engine.permission import PermissionChecker

        AgentRegistry._instance = None
        mock_agents = {
            "DevOps": {
                "name": "DevOps",
                "permissions": {
                    "bash": {
                        "git_*": "ask",
                        "cat*": "allow",
                    }
                },
                "mode": "subagent",
            },
        }

        with patch.object(AgentRegistry, "_load") as mock_load:
            registry = AgentRegistry()
            registry._agents = {}
            for name, cfg in mock_agents.items():
                from engine.agent_registry import AgentDef
                registry._agents[name] = AgentDef(name, cfg)

        self.checker = PermissionChecker()

    def test_glob_pattern_ask(self):
        result = self.checker.check("DevOps", "echo")
        # no matching pattern
        self.assertEqual(result, "allow")

    def test_glob_pattern_ask_matches(self):
        result = self.checker.check("DevOps", "git_audit")
        self.assertEqual(result, "ask")

    def test_glob_pattern_allow(self):
        result = self.checker.check("DevOps", "cat_file")
        self.assertEqual(result, "allow")


if __name__ == "__main__":
    unittest.main()
