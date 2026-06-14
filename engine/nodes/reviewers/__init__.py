"""
審查器基類與共用模型

定義 ReviewType 枚舉、ReviewResult 模型與 Reviewer 基類。
"""

from abc import ABC, abstractmethod
from enum import Enum
from pydantic import BaseModel, Field
from typing import List, Optional


class ReviewType(Enum):
    """審查類型枚舉"""
    TECH_SPEC = "tech_spec"
    CODE_QUALITY = "code_quality"
    SECURITY = "security"
    TEST_COVERAGE = "test_coverage"
    DOCUMENTATION = "documentation"


class ReviewResult(BaseModel):
    """審查結果模型"""
    review_type: ReviewType
    passed: bool
    issues: List[str] = Field(default_factory=list)
    feedback: str
    suggestions: List[str] = Field(default_factory=list)

    class Config:
        use_enum_values = False


class Reviewer(ABC):
    """審查器基類"""

    @abstractmethod
    async def review(self, state: dict) -> ReviewResult:
        """執行審查"""
        pass

    def _format_issues(self, issues: List[str]) -> str:
        """格式化問題清單"""
        if not issues:
            return ""
        return "\n".join(f"- {issue}" for issue in issues)

    def _count_severity(self, issues: List[str], severity: str) -> int:
        """計算特定嚴重程度的問題數量"""
        icons = {
            "critical": "🔴",
            "high": "🟠",
            "medium": "🟡",
            "low": "🟢"
        }
        icon = icons.get(severity, "⚪")
        return len([i for i in issues if i.startswith(icon)])
