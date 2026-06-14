"""
測試 Agent 節點客製化實作
"""

import pytest
import asyncio
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from datetime import datetime

# Models
from engine.nodes.agent_models import (
    UserStory,
    Priority,
    POOutput,
    Task,
    TaskStatus,
    TaskPlan,
    TestCase,
    TestPlan,
    TestResults,
    Vulnerability,
    Severity,
    SecurityReport,
    DocType,
    DocSection,
    Documentation,
    DeploymentStage,
    DeploymentStatus,
    DeploymentResult,
)

# Nodes
from engine.nodes.po_node import create_po_node
from engine.nodes.security_node import create_security_node, _scan_code
from engine.nodes.qa_node import create_qa_node
from engine.nodes.doc_node import create_doc_node
from engine.nodes.devops_node import create_devops_node


class TestPONode:
    """測試 PO 節點"""

    @pytest.fixture
    def mock_config(self):
        return {"agents": {"po": {}}}

    @pytest.fixture
    def mock_llm(self):
        llm = Mock()
        structured_output = AsyncMock()
        structured_output.ainvoke = AsyncMock(return_value=POOutput(
            user_stories=[
                UserStory(
                    title="用戶登入",
                    as_a="用戶",
                    i_want="能夠使用帳號密碼登入系統",
                    so_that="我可以訪問我的個人資料",
                    ac_items=["輸入正確帳號密碼可登入", "輸入錯誤顯示提示"],
                    priority=Priority.P0,
                    story_points=3
                )
            ],
            clarifications_needed=[],
            assumptions=[]
        ))
        llm.with_structured_output = Mock(return_value=structured_output)
        return llm

    @pytest.mark.asyncio
    async def test_po_node_creates_user_stories(self, mock_config, mock_llm):
        """測試 PO 節點生成用戶故事"""
        node = create_po_node(mock_config, mock_llm)
        
        state = {
            "messages": [Mock(content="我想要一個登入功能")]
        }
        
        result = await node(state)
        
        assert result["sender"] == "PO"
        assert "user_stories" in result
        assert len(result["user_stories"]) == 1
        assert result["user_stories"][0]["title"] == "用戶登入"


class TestSecurityNode:
    """測試 Security 節點"""

    @pytest.fixture
    def mock_config(self):
        return {"agents": {"security": {}}}

    @pytest.fixture
    def mock_llm(self):
        return Mock()

    def test_scan_detects_sql_injection(self):
        """測試 SQL 注入檢測"""
        vulnerable_code = """
def get_user(user_id):
    query = "SELECT * FROM users WHERE id = " + user_id
    cursor.execute(query)
    return cursor.fetchone()
"""
        vulns = _scan_code(vulnerable_code)
        assert len(vulns) > 0
        assert any(v.type == "Sql Injection" for v in vulns)

    def test_scan_detects_xss(self):
        """測試 XSS 檢測"""
        vulnerable_code = """
function display(content) {
    document.getElementById('output').innerHTML = content;
}
"""
        vulns = _scan_code(vulnerable_code)
        assert len(vulns) > 0
        assert any(v.type == "Xss" for v in vulns)

    def test_scan_detects_command_injection(self):
        """測試命令注入檢測"""
        vulnerable_code = """
import subprocess
def run_cmd(cmd):
    subprocess.call(cmd, shell=True)
"""
        vulns = _scan_code(vulnerable_code)
        assert len(vulns) > 0
        assert any(v.type == "Command Injection" for v in vulns)

    def test_scan_detects_hardcoded_secrets(self):
        """測試硬編碼密碼檢測"""
        vulnerable_code = """
DB_PASSWORD = "my_secret_password_123"
API_KEY = "sk-abc123def456"
"""
        vulns = _scan_code(vulnerable_code)
        assert len(vulns) > 0
        assert any(v.type == "Hardcoded Secrets" for v in vulns)

    @pytest.mark.asyncio
    async def test_security_node_returns_report(self, mock_config, mock_llm):
        """測試 Security 節點返回報告"""
        node = create_security_node(mock_config, mock_llm)
        
        state = {
            "current_code": "password = '123456'"
        }
        
        result = await node(state)
        
        assert result["sender"] == "Security"
        assert "security_report" in result


class TestQANode:
    """測試 QA 節點"""

    @pytest.fixture
    def mock_config(self):
        return {"agents": {"qa": {}}}

    @pytest.fixture
    def mock_llm(self):
        llm = Mock()
        structured_output = AsyncMock()
        structured_output.ainvoke = AsyncMock(return_value=TestPlan(
            unit_tests=[
                TestCase(
                    test_id="UT-001",
                    test_type="unit",
                    description="測試登入成功",
                    ac_reference="AC-1",
                    expected_result="返回成功狀態"
                )
            ],
            integration_tests=[],
            edge_cases=[],
            coverage_estimate=0.85
        ))
        llm.with_structured_output = Mock(return_value=structured_output)
        return llm

    @pytest.mark.asyncio
    async def test_qa_node_generates_test_plan(self, mock_config, mock_llm):
        """測試 QA 節點生成測試計畫"""
        node = create_qa_node(mock_config, mock_llm)
        
        state = {
            "tech_spec": "登入功能實作",
            "ac_items": [{"id": "AC-1", "description": "正確登入"}],
            "current_code": "def login(): pass"
        }
        
        result = await node(state)
        
        assert result["sender"] == "QA"
        assert "test_plan" in result
        assert "test_results" in result


class TestDocNode:
    """測試 Doc 節點"""

    @pytest.fixture
    def mock_config(self):
        return {"agents": {"doc": {}}}

    @pytest.fixture
    def mock_llm(self):
        return Mock()

    @pytest.mark.asyncio
    async def test_doc_node_generates_readme(self, mock_config, mock_llm):
        """測試 Doc 節點生成 README"""
        node = create_doc_node(mock_config, mock_llm)
        
        state = {
            "doc_type": "readme",
            "tech_spec": Mock(project_name="TestProject", description="測試專案"),
            "ac_items": []
        }
        
        result = await node(state)
        
        assert result["sender"] == "Doc"
        assert "docs" in result

    @pytest.mark.asyncio
    async def test_doc_node_generates_api_docs(self, mock_config, mock_llm):
        """測試 Doc 節點生成 API 文件"""
        node = create_doc_node(mock_config, mock_llm)
        
        state = {
            "doc_type": "api",
            "current_code": "def hello(): pass\ndef world(): pass",
            "tech_spec": None,
            "adr_log": []
        }
        
        result = await node(state)
        
        assert result["sender"] == "Doc"


class TestDevOpsNode:
    """測試 DevOps 節點"""

    @pytest.fixture
    def mock_config(self):
        return {"agents": {"devops": {}}}

    @pytest.fixture
    def mock_llm(self):
        return Mock()

    @pytest.mark.asyncio
    async def test_devops_node_executes_deployment(self, mock_config, mock_llm):
        """測試 DevOps 節點執行部署"""
        node = create_devops_node(mock_config, mock_llm)
        
        state = {
            "deployment_stage": "build"
        }
        
        result = await node(state)
        
        assert result["sender"] == "DevOps"
        assert "deployment_status" in result

    @pytest.mark.asyncio
    async def test_devops_node_checks_load(self, mock_config, mock_llm):
        """測試 DevOps 節點檢查負載"""
        node = create_devops_node(mock_config, mock_llm)
        
        state = {
            "deployment_stage": "production"
        }
        
        result = await node(state)
        
        assert result["sender"] == "DevOps"


class TestModels:
    """測試資料模型"""

    def test_user_story_model(self):
        """測試 UserStory 模型"""
        story = UserStory(
            title="測試故事",
            as_a="用戶",
            i_want="功能",
            so_that="目的",
            ac_items=["AC1", "AC2"],
            priority=Priority.P1,
            story_points=5
        )
        
        assert story.title == "測試故事"
        assert story.priority == Priority.P1
        assert story.story_points == 5
        assert len(story.ac_items) == 2

    def test_vulnerability_model(self):
        """測試 Vulnerability 模型"""
        vuln = Vulnerability(
            type="SQL Injection",
            severity=Severity.CRITICAL,
            location="line 42",
            description="可能的 SQL 注入",
            recommendation="使用參數化查詢",
            cwe_id="CWE-89"
        )
        
        assert vuln.type == "SQL Injection"
        assert vuln.severity == Severity.CRITICAL
        assert vuln.cwe_id == "CWE-89"

    def test_deployment_result_model(self):
        """測試 DeploymentResult 模型"""
        result = DeploymentResult(
            stage=DeploymentStage.BUILD,
            status=DeploymentStatus.SUCCESS,
            logs=["Building...", "Done"],
            rollback_available=True,
            metrics={"build_time": 42.0}
        )
        
        assert result.stage == DeploymentStage.BUILD
        assert result.status == DeploymentStatus.SUCCESS
        assert len(result.logs) == 2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
