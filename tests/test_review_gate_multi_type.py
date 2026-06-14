"""
ReviewGate 多類型審查測試
"""

import pytest
from unittest.mock import Mock, AsyncMock, patch

from engine.nodes.reviewers import ReviewType, ReviewResult
from engine.nodes.reviewers.tech_spec_reviewer import TechSpecReviewer
from engine.nodes.reviewers.code_quality_reviewer import CodeQualityReviewer
from engine.nodes.reviewers.security_reviewer import SecurityReviewer
from engine.nodes.reviewers.test_coverage_reviewer import TestCoverageReviewer
from engine.nodes.reviewers.documentation_reviewer import DocumentationReviewer
from engine.nodes.review_gate import REVIEWER_MAP, review_gate_node


class TestReviewModels:
    """測試審查模型"""

    def test_review_type_enum(self):
        """測試 ReviewType 枚舉值"""
        assert ReviewType.TECH_SPEC.value == "tech_spec"
        assert ReviewType.CODE_QUALITY.value == "code_quality"
        assert ReviewType.SECURITY.value == "security"
        assert ReviewType.TEST_COVERAGE.value == "test_coverage"
        assert ReviewType.DOCUMENTATION.value == "documentation"

    def test_review_result_model(self):
        """測試 ReviewResult 模型"""
        result = ReviewResult(
            review_type=ReviewType.SECURITY,
            passed=True,
            issues=["test issue"],
            feedback="test feedback",
            suggestions=["fix it"]
        )
        assert result.review_type == ReviewType.SECURITY
        assert result.passed is True
        assert len(result.issues) == 1
        assert result.feedback == "test feedback"


class TestTechSpecReviewer:
    """測試 TechSpec 審查器"""

    @pytest.fixture
    def reviewer(self):
        return TechSpecReviewer()

    @pytest.mark.asyncio
    async def test_review_missing_tech_spec(self, reviewer):
        """測試 TechSpec 不存在"""
        state = {}
        result = await reviewer.review(state)
        assert result.passed is False
        assert "TechSpec 不存在" in result.issues

    @pytest.mark.asyncio
    async def test_review_empty_stack(self, reviewer):
        """測試技術棧為空"""
        state = {
            "tech_spec": {
                "stack": [],
                "rationale": "test",
                "summary": "test",
                "risks": []
            }
        }
        result = await reviewer.review(state)
        assert result.passed is False
        assert any("技術棧" in i for i in result.issues)

    @pytest.mark.asyncio
    async def test_review_passes_with_valid_spec(self, reviewer):
        """測試有效 TechSpec 通過審查"""
        state = {
            "tech_spec": {
                "stack": [
                    {"domain": "Backend", "selected": "FastAPI", "reason": "Python 生態"}
                ],
                "rationale": "選擇 Python 技術棧",
                "summary": "使用 FastAPI + PostgreSQL",
                "risks": [
                    {"description": "性能瓶頸", "severity": "medium", "mitigation": "優化查詢"}
                ]
            }
        }
        result = await reviewer.review(state)
        assert result.passed is True


class TestCodeQualityReviewer:
    """測試代碼品質審查器"""

    @pytest.fixture
    def reviewer(self):
        return CodeQualityReviewer()

    @pytest.mark.asyncio
    async def test_review_empty_code(self, reviewer):
        """測試空代碼"""
        state = {"current_code": ""}
        result = await reviewer.review(state)
        assert result.passed is True
        assert "無代碼需審查" in result.feedback

    @pytest.mark.asyncio
    async def test_detect_hardcoded_secrets(self, reviewer):
        """測試檢測硬編碼密鑰"""
        vulnerable_code = '''
def get_connection():
    password = "my_secret_password"
    api_key = "sk-1234567890abcdef"
    return connect(password, api_key)
'''
        state = {"current_code": vulnerable_code}
        result = await reviewer.review(state)
        assert result.passed is False  # critical issues
        assert any("硬編碼" in i for i in result.issues)

    @pytest.mark.asyncio
    async def test_detect_bare_except(self, reviewer):
        """測試檢測 bare except"""
        bad_code = '''
def risky_operation():
    try:
        do_something()
    except:
        pass
'''
        state = {"current_code": bad_code}
        result = await reviewer.review(state)
        assert any("bare except" in i for i in result.issues)

    @pytest.mark.asyncio
    async def test_clean_code_passes(self, reviewer):
        """測試乾淨代碼通過審查"""
        clean_code = '''
def calculate_sum(numbers: list[int]) -> int:
    """計算數字總和"""
    try:
        return sum(numbers)
    except TypeError:
        return 0
'''
        state = {"current_code": clean_code}
        result = await reviewer.review(state)
        # 可能會有一些 warning 但不應有 critical
        assert result.passed is True


class TestSecurityReviewer:
    """測試安全審查器"""

    @pytest.fixture
    def reviewer(self):
        return SecurityReviewer()

    @pytest.mark.asyncio
    async def test_review_empty_report(self, reviewer):
        """測試無安全報告"""
        state = {}
        result = await reviewer.review(state)
        assert result.passed is True
        assert "無安全報告" in result.feedback

    @pytest.mark.asyncio
    async def test_review_critical_vulnerability(self, reviewer):
        """測試嚴重漏洞不通過"""
        state = {
            "security_report": {
                "vulnerabilities": [
                    {
                        "type": "SQL Injection",
                        "severity": "critical",
                        "location": "line 10",
                        "description": "User input directly concatenated"
                    }
                ]
            }
        }
        result = await reviewer.review(state)
        assert result.passed is False
        assert any("SQL Injection" in i for i in result.issues)

    @pytest.mark.asyncio
    async def test_review_medium_vulnerability_passes(self, reviewer):
        """測試中低風險漏洞通過"""
        state = {
            "security_report": {
                "vulnerabilities": [
                    {
                        "type": "Info Disclosure",
                        "severity": "medium",
                        "location": "logs",
                        "description": "Verbose logging"
                    }
                ]
            }
        }
        result = await reviewer.review(state)
        assert result.passed is True


class TestTestCoverageReviewer:
    """測試測試覆蓋審查器"""

    @pytest.fixture
    def reviewer(self):
        return TestCoverageReviewer(coverage_threshold=0.8, min_tests=1)

    @pytest.mark.asyncio
    async def test_review_no_tests(self, reviewer):
        """測試無測試結果"""
        state = {}
        result = await reviewer.review(state)
        assert result.passed is False
        assert "無測試結果" in result.issues

    @pytest.mark.asyncio
    async def test_review_failed_tests(self, reviewer):
        """測試失敗測試不通過"""
        state = {
            "test_results": {
                "passed": 5,
                "failed": 2,
                "skipped": 0,
                "coverage": 0.9
            }
        }
        result = await reviewer.review(state)
        assert result.passed is False
        assert any("失敗" in i for i in result.issues)

    @pytest.mark.asyncio
    async def test_review_low_coverage(self, reviewer):
        """測試低覆蓋率警告"""
        state = {
            "test_results": {
                "passed": 10,
                "failed": 0,
                "skipped": 0,
                "coverage": 0.5  # 低於 80%
            }
        }
        result = await reviewer.review(state)
        assert result.passed is True  # 通過但因為沒有失敗
        assert any("覆蓋率" in i for i in result.issues)

    @pytest.mark.asyncio
    async def test_review_passes_with_high_coverage(self, reviewer):
        """測試高覆蓋率通過"""
        state = {
            "test_results": {
                "passed": 20,
                "failed": 0,
                "skipped": 0,
                "coverage": 0.95
            }
        }
        result = await reviewer.review(state)
        assert result.passed is True


class TestDocumentationReviewer:
    """測試文件審查器"""

    @pytest.fixture
    def reviewer(self):
        return DocumentationReviewer()

    @pytest.mark.asyncio
    async def test_review_missing_readme(self, reviewer):
        """測試缺少 README"""
        state = {"docs": ""}
        result = await reviewer.review(state)
        assert any("README" in i for i in result.issues)

    @pytest.mark.asyncio
    async def test_review_missing_sections(self, reviewer):
        """測試 README 缺少段落"""
        state = {"docs": "README\n===\n\nSome content here."}
        result = await reviewer.review(state)
        assert any("缺少" in i for i in result.issues)

    @pytest.mark.asyncio
    async def test_review_complete_docs(self, reviewer):
        """測試完整文件通過"""
        state = {
            "docs": """
README
===

安裝
---

pip install package

使用
---

python run.py

API
---

GET /api/health

CHANGELOG
===

## 1.0.0 - 2026-05-22

- Initial release
"""
        }
        result = await reviewer.review(state)
        assert result.passed is True


class TestReviewGateIntegration:
    """測試 ReviewGate 整合"""

    def test_reviewer_map_contains_all_types(self):
        """測試審查器映射表完整"""
        assert "Architect" in REVIEWER_MAP
        assert "Coder" in REVIEWER_MAP
        assert "Security" in REVIEWER_MAP
        assert "QA" in REVIEWER_MAP
        assert "Doc" in REVIEWER_MAP

    @pytest.mark.asyncio
    async def test_review_gate_unknown_sender(self):
        """測試未知 sender 跳過審查"""
        state = {"sender": "Unknown"}
        result = await review_gate_node(state)
        assert result["sender"] == "ReviewGate"
        assert "無需審查" in result["messages"][0].content

    @pytest.mark.asyncio
    async def test_review_gate_coder_passes(self):
        """測試 Coder 代碼審查通過"""
        state = {
            "sender": "Coder",
            "current_code": "def hello() -> str:\n    return 'hello'"
        }
        result = await review_gate_node(state)
        assert result["sender"] == "ReviewGate"
        assert result.get("review_passed", False) is True

    @pytest.mark.asyncio
    async def test_review_gate_coder_fails_on_secrets(self):
        """測試 Coder 代碼審查失敗（硬編碼密鑰）"""
        state = {
            "sender": "Coder",
            "current_code": 'password = "secret123"'
        }
        result = await review_gate_node(state)
        assert result["sender"] == "ReviewGate"
        assert result.get("review_passed", True) is False

    @pytest.mark.asyncio
    async def test_review_gate_security_with_vulnerability(self):
        """測試 Security 安全審查"""
        state = {
            "sender": "Security",
            "security_report": {
                "vulnerabilities": [
                    {"type": "XSS", "severity": "high", "location": "line 5", "description": "Unescaped output"}
                ]
            }
        }
        result = await review_gate_node(state)
        assert result["sender"] == "ReviewGate"
        # high severity 會導致不通過
        assert result.get("review_passed", True) is False

    @pytest.mark.asyncio
    async def test_review_gate_qa_with_failures(self):
        """測試 QA 測試審查"""
        state = {
            "sender": "QA",
            "test_results": {
                "passed": 8,
                "failed": 2,
                "skipped": 0,
                "coverage": 0.75
            }
        }
        result = await review_gate_node(state)
        assert result["sender"] == "ReviewGate"
        assert result.get("review_passed", True) is False


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
