"""
任務資源消耗權重模型

定義不同任務類型的資源消耗權重，用於動態並行度計算。
"""

from pydantic import BaseModel, Field, ConfigDict
from typing import Dict, Literal


class TaskWeight(BaseModel):
    """任務資源消耗權重"""
    
    model_config = ConfigDict(use_enum_values=True)
    
    task_type: str = Field(description="任務類型")
    cpu_weight: float = Field(description="CPU 權重", ge=0, le=1)
    memory_weight: float = Field(description="記憶體權重", ge=0, le=1)
    io_weight: float = Field(description="I/O 權重", ge=0, le=1)
    llm_weight: float = Field(description="LLM 呼叫權重", ge=0, le=1)
    duration_estimate: float = Field(description="預估執行時間（秒）", ge=0)
    
    @property
    def total_weight(self) -> float:
        """總權重（用於並行度計算）"""
        return (
            self.cpu_weight * 0.3 +
            self.memory_weight * 0.2 +
            self.io_weight * 0.2 +
            self.llm_weight * 0.3
        )
    
    def to_dict(self) -> Dict[str, float]:
        """轉換為字典"""
        return {
            "task_type": self.task_type,
            "cpu_weight": self.cpu_weight,
            "memory_weight": self.memory_weight,
            "io_weight": self.io_weight,
            "llm_weight": self.llm_weight,
            "duration_estimate": self.duration_estimate,
            "total_weight": self.total_weight
        }


# 預設權重表
DEFAULT_WEIGHTS: Dict[str, TaskWeight] = {
    "web_search": TaskWeight(
        task_type="web_search",
        cpu_weight=0.1,
        memory_weight=0.1,
        io_weight=0.8,  # 網路 I/O
        llm_weight=0.2,
        duration_estimate=5
    ),
    "code_generation": TaskWeight(
        task_type="code_generation",
        cpu_weight=0.3,
        memory_weight=0.5,
        io_weight=0.1,
        llm_weight=1.0,  # 重量級 LLM 呼叫
        duration_estimate=30
    ),
    "test_execution": TaskWeight(
        task_type="test_execution",
        cpu_weight=0.8,  # 高 CPU
        memory_weight=0.4,
        io_weight=0.3,
        llm_weight=0.1,
        duration_estimate=15
    ),
    "file_write": TaskWeight(
        task_type="file_write",
        cpu_weight=0.1,
        memory_weight=0.1,
        io_weight=0.5,  # 磁碟 I/O
        llm_weight=0.0,
        duration_estimate=2
    ),
    "git_operation": TaskWeight(
        task_type="git_operation",
        cpu_weight=0.1,
        memory_weight=0.2,
        io_weight=0.7,
        llm_weight=0.0,
        duration_estimate=3
    ),
    "code_review": TaskWeight(
        task_type="code_review",
        cpu_weight=0.2,
        memory_weight=0.3,
        io_weight=0.2,
        llm_weight=0.7,  # 中等 LLM 呼叫
        duration_estimate=20
    ),
    "security_scan": TaskWeight(
        task_type="security_scan",
        cpu_weight=0.6,
        memory_weight=0.5,
        io_weight=0.3,
        llm_weight=0.3,
        duration_estimate=25
    ),
    "documentation": TaskWeight(
        task_type="documentation",
        cpu_weight=0.1,
        memory_weight=0.2,
        io_weight=0.3,
        llm_weight=0.6,
        duration_estimate=15
    ),
    "refactoring": TaskWeight(
        task_type="refactoring",
        cpu_weight=0.4,
        memory_weight=0.4,
        io_weight=0.2,
        llm_weight=0.8,
        duration_estimate=25
    ),
    "bug_fix": TaskWeight(
        task_type="bug_fix",
        cpu_weight=0.3,
        memory_weight=0.3,
        io_weight=0.2,
        llm_weight=0.7,
        duration_estimate=20
    ),
}

# 預設未知任務權重
DEFAULT_UNKNOWN_WEIGHT = TaskWeight(
    task_type="unknown",
    cpu_weight=0.5,
    memory_weight=0.5,
    io_weight=0.5,
    llm_weight=0.5,
    duration_estimate=10
)


def get_task_weight(task_type: str) -> TaskWeight:
    """取得任務權重"""
    return DEFAULT_WEIGHTS.get(task_type, DEFAULT_UNKNOWN_WEIGHT)


def calculate_batch_weight(task_types: list) -> float:
    """計算批次總權重"""
    return sum(get_task_weight(t).total_weight for t in task_types)
