"""
Agent 節點輸出模型定義
"""

from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional, Literal
from pydantic import BaseModel, Field


# ==================== PO 節點 ====================

class Priority(str, Enum):
    """優先級"""
    P0 = "P0"  # Critical
    P1 = "P1"  # High
    P2 = "P2"  # Medium
    P3 = "P3"  # Low


class UserStory(BaseModel):
    """用戶故事結構"""
    title: str = Field(description="故事標題")
    as_a: str = Field(description="作為一個...")
    i_want: str = Field(description="我想要...")
    so_that: str = Field(description="以便...")
    ac_items: List[str] = Field(description="驗收標準清單", default_factory=list)
    priority: Priority = Field(description="優先級")
    story_points: int = Field(description="故事點數（1-13）", ge=1, le=13)


class POOutput(BaseModel):
    """PO 節點輸出"""
    user_stories: List[UserStory] = Field(default_factory=list)
    clarifications_needed: List[str] = Field(default_factory=list)
    assumptions: List[str] = Field(default_factory=list)


# ==================== PM 節點 ====================

class TaskStatus(str, Enum):
    """任務狀態"""
    TODO = "todo"
    IN_PROGRESS = "in-progress"
    DONE = "done"
    BLOCKED = "blocked"


class Task(BaseModel):
    """任務結構"""
    task_id: str = Field(description="任務ID（T001, T002...）")
    title: str = Field(description="任務標題")
    description: str = Field(description="任務描述")
    assignee: str = Field(description="負責角色", default="Coder")
    status: TaskStatus = Field(default=TaskStatus.TODO)
    depends_on: List[str] = Field(default_factory=list, description="依賴任務ID")
    estimated_hours: float = Field(description="預估工時", default=1.0)


class TaskPlan(BaseModel):
    """任務計畫"""
    tasks: List[Task] = Field(default_factory=list)
    dependencies: Dict[str, List[str]] = Field(default_factory=dict, description="task_id -> depends_on")
    total_estimated_hours: float = Field(default=0.0)
    risks: List[str] = Field(default_factory=list)


# ==================== QA 節點 ====================

class TestCase(BaseModel):
    """測試案例"""
    test_id: str = Field(description="測試ID")
    test_type: Literal["unit", "integration", "e2e", "edge_case"] = Field(description="測試類型")
    description: str = Field(description="測試描述")
    ac_reference: Optional[str] = Field(description="關聯的AC ID", default=None)
    expected_result: str = Field(description="預期結果")


class TestPlan(BaseModel):
    """測試計畫"""
    unit_tests: List[TestCase] = Field(default_factory=list)
    integration_tests: List[TestCase] = Field(default_factory=list)
    edge_cases: List[TestCase] = Field(default_factory=list)
    coverage_estimate: float = Field(description="覆蓋率估計", ge=0, le=1, default=0.8)


class TestResults(BaseModel):
    """測試結果"""
    passed: int = Field(default=0)
    failed: int = Field(default=0)
    skipped: int = Field(default=0)
    coverage: float = Field(default=0.0)
    errors: List[str] = Field(default_factory=list)


# ==================== Security 節點 ====================

class Severity(str, Enum):
    """漏洞嚴重程度"""
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class Vulnerability(BaseModel):
    """漏洞結構"""
    type: str = Field(description="漏洞類型")
    severity: Severity = Field(description="嚴重程度")
    location: str = Field(description="位置（檔案:行號）")
    description: str = Field(description="描述")
    recommendation: str = Field(description="修復建議")
    cwe_id: Optional[str] = Field(description="CWE編號", default=None)


class SecurityReport(BaseModel):
    """安全報告"""
    vulnerabilities: List[Vulnerability] = Field(default_factory=list)
    scan_timestamp: datetime = Field(default_factory=datetime.now)
    passed: bool = Field(description="是否通過檢查", default=False)
    summary: str = Field(description="掃描摘要", default="")


# ==================== Doc 節點 ====================

class DocType(str, Enum):
    """文件類型"""
    README = "readme"
    API = "api"
    CHANGELOG = "changelog"
    ARCHITECTURE = "architecture"
    USER_GUIDE = "user_guide"


class DocSection(BaseModel):
    """文件段落"""
    title: str = Field(description="段落標題")
    content: str = Field(description="段落內容")
    level: int = Field(description="標題層級（1-6）", ge=1, le=6, default=2)


class Documentation(BaseModel):
    """文件結構"""
    doc_type: DocType = Field(description="文件類型")
    sections: List[DocSection] = Field(default_factory=list)
    last_updated: datetime = Field(default_factory=datetime.now)


# ==================== DevOps 節點 ====================

class DeploymentStage(str, Enum):
    """部署階段"""
    BUILD = "build"
    TEST = "test"
    STAGING = "staging"
    PRODUCTION = "production"
    ROLLBACK = "rollback"


class DeploymentStatus(str, Enum):
    """部署狀態"""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"


class DeploymentResult(BaseModel):
    """部署結果"""
    stage: DeploymentStage = Field(description="部署階段")
    status: DeploymentStatus = Field(description="狀態")
    logs: List[str] = Field(default_factory=list)
    rollback_available: bool = Field(default=True)
    metrics: Dict[str, float] = Field(default_factory=dict)
