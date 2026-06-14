from typing import List, Optional, Literal
from pydantic import BaseModel, Field
from datetime import date


class ACItem(BaseModel):
    id: str = Field(description="AC 唯一識別碼，例如 ac_001, ac_002")
    description: str = Field(description="AC 描述，例如「用戶可以登入」")
    source: Literal["po", "architect", "planner", "user"] = Field(
        default="planner", description="AC 來源角色"
    )
    priority: Literal["P0", "P1", "P2", "P3"] = Field(
        default="P2", description="AC 優先級"
    )


class SubTask(BaseModel):
    task_id: str = Field(description="任務唯一識別碼，例如 task_01, task_02")
    worker_type: str = Field(
        description="負責的 Worker 類型：coder, researcher, qa, devops, doc, security"
    )
    objective: str = Field(description="該子任務的具體目標與執行指令（清晰無歧義）")
    input_data: str = Field(
        description="Worker 執行所需的最小上下文（僅含必要資訊，不傳遞多餘資料）"
    )
    depends_on: List[str] = Field(
        default=[],
        description="此任務依賴的其他 task_id。若無依賴則為空陣列，代表可平行執行"
    )
    ac_ids: List[str] = Field(
        default=[],
        description="此任務覆蓋的 AC 項目 ID 清單，例如 ['ac_001', 'ac_002']"
    )
    complexity: Literal["low", "medium", "high"] = Field(
        default="medium",
        description="任務複雜度：low（簡單，如修改設定檔）、medium（中等，如新增 API）、high（困難，如架構變更）"
    )
    priority: Literal["P0", "P1", "P2", "P3"] = Field(
        default="P2",
        description="任務優先級：P0（最高，阻塞性）、P1（高，重要功能）、P2（中，一般功能）、P3（低，可延後）"
    )


class TechChoice(BaseModel):
    domain: str = Field(description="技術領域，例如 frontend, backend, database, cache, deployment")
    options: List[str] = Field(description="考慮的選項清單，例如 ['React', 'Vue', 'Svelte']")
    selected: str = Field(description="最終選擇的技術")
    reason: str = Field(description="選擇理由，說明為何選此技術而非其他選項")


class Risk(BaseModel):
    description: str = Field(description="風險描述")
    mitigation: str = Field(description="緩解措施")
    severity: Literal["low", "medium", "high"] = Field(description="嚴重程度")


class TechSpec(BaseModel):
    stack: List[TechChoice] = Field(description="技術棧決策清單")
    rationale: str = Field(description="整體技術選型原則與考量")
    constraints: List[str] = Field(description="已知限制與約束")
    risks: List[Risk] = Field(description="風險評估")
    summary: str = Field(description="供開發者使用的簡潔摘要，約 100-200 字")


class ADREntry(BaseModel):
    title: str = Field(description="ADR 標題")
    status: Literal["proposed", "accepted", "deprecated"] = Field(
        default="accepted", description="決策狀態"
    )
    context: str = Field(description="決策背景與驅動因素")
    decision: str = Field(description="做出的決策")
    consequences: str = Field(description="決策帶來的影響")
    date: str = Field(default_factory=lambda: date.today().isoformat(), description="決策日期")


class TaskPlan(BaseModel):
    thought_process: str = Field(
        description="拆解時的思考邏輯，說明為何這樣拆解、如何平衡平行度、如何避免循環依賴"
    )
    tasks: List[SubTask] = Field(description="拆解後的子任務清單")
    ac_items: List[ACItem] = Field(
        default=[],
        description="從需求中提取的驗收條件 (AC) 清單"
    )